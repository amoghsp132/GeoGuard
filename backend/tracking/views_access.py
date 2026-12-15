"""Access control API: site type, roles, area types and zone access rules.

Security staff may read everything; only administrators may change it.
"""
from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.permissions import SAFE_METHODS, AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .access import decide, load_rules_for_role
from .auth import STAFF_ROLES, ensure_profile, error_response, get_role
from .models import AccessRole, AreaType, Organisation, RestrictedZone, SiteSettings, Vehicle, ZoneAccessRule
from .serializers import (
    AccessRoleSerializer,
    AreaTypeSerializer,
    OrganisationSerializer,
    SiteSettingsSerializer,
    ZoneAccessRuleSerializer,
)


class StaffReadAdminWrite(BasePermission):
    message = 'Administrator access is required to change access control.'

    def has_permission(self, request, view):
        role = get_role(request.user)
        if request.method in SAFE_METHODS:
            return role in STAFF_ROLES
        return role == 'ADMIN'


class SiteSettingsAPIView(APIView):
    permission_classes = [StaffReadAdminWrite]

    def get(self, request):
        site = SiteSettings.load()
        data = SiteSettingsSerializer(site).data
        data['active_role_sets'] = sorted(site.active_role_sets())
        return Response(data)

    def put(self, request):
        site = SiteSettings.load()
        serializer = SiteSettingsSerializer(site, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        if site.site_name:
            Organisation.objects.get_or_create(name=site.site_name, defaults={'org_type': site.site_type})
        data = serializer.data
        data['active_role_sets'] = sorted(site.active_role_sets())
        return Response(data)


class AccessRoleViewSet(viewsets.ModelViewSet):
    serializer_class = AccessRoleSerializer
    permission_classes = [StaffReadAdminWrite]

    def get_queryset(self):
        queryset = AccessRole.objects.all()
        if self.request.query_params.get('active') == '1':
            queryset = queryset.filter(role_set__in=SiteSettings.load().active_role_sets())
        return queryset

    def destroy(self, request, *args, **kwargs):
        role = self.get_object()
        if role.is_builtin:
            return error_response('Built-in roles cannot be deleted.', status.HTTP_409_CONFLICT)
        if role.subjects.exists():
            return error_response('Reassign the people and vehicles that use this role first.',
                                  status.HTTP_409_CONFLICT)
        return super().destroy(request, *args, **kwargs)


class AreaTypeViewSet(viewsets.ModelViewSet):
    serializer_class = AreaTypeSerializer
    permission_classes = [StaffReadAdminWrite]
    queryset = AreaType.objects.all()

    def destroy(self, request, *args, **kwargs):
        area_type = self.get_object()
        if area_type.is_builtin:
            return error_response('Built-in area types cannot be deleted.', status.HTTP_409_CONFLICT)
        if RestrictedZone.objects.filter(zone_type=area_type.code).exists():
            return error_response('Zones still use this area type.', status.HTTP_409_CONFLICT)
        return super().destroy(request, *args, **kwargs)


class OrganisationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganisationSerializer
    permission_classes = [StaffReadAdminWrite]
    queryset = Organisation.objects.all().order_by('name')


class ZoneAccessRuleViewSet(viewsets.ModelViewSet):
    serializer_class = ZoneAccessRuleSerializer
    permission_classes = [StaffReadAdminWrite]

    def get_queryset(self):
        queryset = ZoneAccessRule.objects.select_related('zone', 'role')
        zone = self.request.query_params.get('zone')
        if zone and zone.isdigit():
            queryset = queryset.filter(zone_id=int(zone))
        return queryset


class AccessMatrixAPIView(APIView):
    """Zones x roles grid for the access-control screen.

    PUT {"zone": 3, "rules": [{"role": 2, "start_time": "09:00", "end_time": "18:00", "days": "01234"}, ...]}
    replaces every rule of that zone in one transaction.
    """
    permission_classes = [StaffReadAdminWrite]

    def get(self, request):
        site = SiteSettings.load()
        roles = AccessRole.objects.filter(role_set__in=site.active_role_sets())
        zones = RestrictedZone.objects.all().select_related('organisation').order_by('name')
        rules = ZoneAccessRule.objects.select_related('zone', 'role').filter(role__in=roles)
        organisation_id = request.query_params.get('organisation')
        if organisation_id:
            if not organisation_id.isdigit():
                return error_response('Organisation must be a numeric site ID.')
            zones = zones.filter(organisation_id=int(organisation_id))
            rules = rules.filter(zone__organisation_id=int(organisation_id))
            roles = roles.filter(id__in=rules.values('role_id')).distinct()
        return Response({
            'site': SiteSettingsSerializer(site).data,
            'roles': AccessRoleSerializer(roles, many=True).data,
            'zones': [{'id': z.id, 'name': z.name, 'zone_type': z.zone_type,
                       'zone_type_label': z.get_zone_type_display(), 'severity': z.severity,
                       'is_active': z.is_active, 'organisation': z.organisation_id,
                       'organisation_name': z.organisation.name if z.organisation_id else ''}
                      for z in zones],
            'rules': ZoneAccessRuleSerializer(rules, many=True).data,
        })

    def put(self, request):
        zone_id = request.data.get('zone')
        rules = request.data.get('rules')
        if not isinstance(zone_id, int) or not isinstance(rules, list):
            return error_response('Send {"zone": <id>, "rules": [...]}.')
        zone = RestrictedZone.objects.filter(id=zone_id).first()
        if zone is None:
            return error_response('Zone not found.', status.HTTP_404_NOT_FOUND)
        serializers = []
        seen = set()
        for item in rules:
            if not isinstance(item, dict):
                return error_response('Each rule must be an object.')
            data = {**item, 'zone': zone.id}
            if data.get('role') in seen:
                return error_response('A role can appear only once per zone.')
            seen.add(data.get('role'))
            ser = ZoneAccessRuleSerializer(data=data)
            if not ser.is_valid():
                return Response({'error': 'Invalid rule.', 'details': ser.errors}, status=status.HTTP_400_BAD_REQUEST)
            serializers.append(ser)
        with transaction.atomic():
            ZoneAccessRule.objects.filter(zone=zone).delete()
            for ser in serializers:
                ser.save()
        saved = ZoneAccessRule.objects.select_related('zone', 'role').filter(zone=zone)
        return Response({'zone': zone.id, 'rules': ZoneAccessRuleSerializer(saved, many=True).data})


class AccessCheckAPIView(APIView):
    """What-if: may this person/vehicle be inside this zone right now?"""
    permission_classes = [StaffReadAdminWrite]

    def get(self, request):
        subject = Vehicle.objects.select_related('access_role').filter(
            vehicle_number=str(request.query_params.get('subject', '')).strip().upper()).first()
        if subject is None:
            return error_response('Unknown person or vehicle ID.', status.HTTP_404_NOT_FOUND)
        rules = load_rules_for_role(subject.access_role)
        results = []
        for zone in RestrictedZone.objects.filter(is_active=True).order_by('name'):
            d = decide(subject, zone, rules)
            results.append({'zone': zone.id, 'zone_name': zone.name, 'allowed': d.allowed, 'reason': d.reason})
        return Response({'subject': subject.vehicle_number, 'name': subject.driver_name,
                         'role': subject.access_role.name if subject.access_role else None,
                         'zones': results})


class PublicAccessRolesAPIView(APIView):
    """Roles a person can pick at sign-up (active for this site; not admin/security)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        from .access import SELF_SERVICE_EXCLUDED
        site = SiteSettings.load()
        roles = (AccessRole.objects.filter(role_set__in=site.active_role_sets())
                 .exclude(code__in=SELF_SERVICE_EXCLUDED).order_by('name'))
        return Response({'site_name': site.site_name,
                         'roles': [{'code': r.code, 'name': r.name, 'description': r.description} for r in roles]})


class PublicOrganisationsAPIView(APIView):
    """Searchable directory of organisations for login & sign-up (never blocks new orgs)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        q = ' '.join(str(request.query_params.get('q') or '').split())
        site = SiteSettings.load()
        if site.site_name and not Organisation.objects.filter(name__iexact=site.site_name).exists():
            Organisation.objects.get_or_create(name=site.site_name, defaults={'org_type': site.site_type})
        qs = Organisation.objects.all()
        if q:
            qs = qs.filter(name__icontains=q)
        orgs = [{'id': o.id, 'name': o.name, 'org_type': o.org_type} for o in qs[:25]]
        return Response({'organisations': orgs})


class MyAccessPermissionsAPIView(APIView):
    """Organisation-to-user access summary for the signed-in user."""

    def get(self, request):
        role = get_role(request.user)
        profile = ensure_profile(request.user)
        org_name = profile.organisation_name or (profile.organisation.name if profile.organisation else '') or SiteSettings.load().site_name
        assigned = (profile.assigned_vehicle_number or '').strip().upper()
        subject = Vehicle.objects.select_related('access_role').filter(vehicle_number=assigned).first() if assigned else None
        active_zones = RestrictedZone.objects.filter(is_active=True).order_by('name')

        if role == 'ADMIN':
            access_role_name = 'Administrator'
            zones = [{'zone': z.id, 'zone_name': z.name, 'zone_type_label': z.get_zone_type_display(),
                      'allowed': True, 'reason': 'Administrator (unrestricted)'} for z in active_zones]
        elif subject is not None:
            access_role_name = subject.access_role.name if subject.access_role else None
            rules = load_rules_for_role(subject.access_role)
            zones = []
            for z in active_zones:
                d = decide(subject, z, rules)
                zones.append({'zone': z.id, 'zone_name': z.name, 'zone_type_label': z.get_zone_type_display(),
                              'allowed': d.allowed, 'reason': d.reason})
        else:
            access_role_name = 'Security staff' if role == 'SECURITY' else None
            zones = [{'zone': z.id, 'zone_name': z.name, 'zone_type_label': z.get_zone_type_display(),
                      'allowed': role == 'SECURITY',
                      'reason': 'Security access' if role == 'SECURITY' else f'No access role assigned; {z.name} is restricted'}
                     for z in active_zones]

        return Response({
            'organisation_name': org_name,
            'organisation_id': profile.org_identifier,
            'assigned_vehicle_number': assigned,
            'access_role_name': access_role_name,
            'zones': zones,
        })
