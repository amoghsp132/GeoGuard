from django.urls import path, include
from rest_framework.routers import DefaultRouter

from .views import (
    RestrictedZoneViewSet,
    VehicleViewSet,
    VehicleLocationUpdateAPIView,
    ViolationLogViewSet,
    DashboardStatsAPIView,
    DashboardAnalyticsAPIView,
    PresetRoutesAPIView,
    SeedDemoDataAPIView,
    RegisterAPIView,
    LoginAPIView,
    LogoutAPIView,
    MeAPIView,
    UpdateLocationAPIView,
    AdminUsersAPIView,
    AdminUserDetailAPIView,
    AdminAuditLogsAPIView,
    AdminMetricsAPIView,
    HealthAPIView,
)
from .views_access import (
    AccessCheckAPIView,
    AccessMatrixAPIView,
    AccessRoleViewSet,
    MyAccessPermissionsAPIView,
    PublicAccessRolesAPIView,
    PublicOrganisationsAPIView,
    OrganisationViewSet,
    AreaTypeViewSet,
    SiteSettingsAPIView,
    ZoneAccessRuleViewSet,
)

router = DefaultRouter()
router.register(r'zones', RestrictedZoneViewSet, basename='zone')
router.register(r'vehicles', VehicleViewSet, basename='vehicle')
router.register(r'violations', ViolationLogViewSet, basename='violation')
router.register(r'access/roles', AccessRoleViewSet, basename='access-role')
router.register(r'access/area-types', AreaTypeViewSet, basename='area-type')
router.register(r'access/organisations', OrganisationViewSet, basename='organisation')
router.register(r'access/rules', ZoneAccessRuleViewSet, basename='access-rule')

urlpatterns = [
    path('health/', HealthAPIView.as_view(), name='health'),
    path('vehicles/location/', VehicleLocationUpdateAPIView.as_view(), name='vehicle-location-update'),
    path('access/site/', SiteSettingsAPIView.as_view(), name='access-site'),
    path('access/matrix/', AccessMatrixAPIView.as_view(), name='access-matrix'),
    path('access/check/', AccessCheckAPIView.as_view(), name='access-check'),
    path('access/my-permissions/', MyAccessPermissionsAPIView.as_view(), name='access-my-permissions'),
    path('public/access-roles/', PublicAccessRolesAPIView.as_view(), name='public-access-roles'),
    path('public/organisations/', PublicOrganisationsAPIView.as_view(), name='public-organisations'),
    path('', include(router.urls)),
    path('dashboard/stats/', DashboardStatsAPIView.as_view(), name='dashboard-stats'),
    path('dashboard/analytics/', DashboardAnalyticsAPIView.as_view(), name='dashboard-analytics'),
    path('simulation/routes/', PresetRoutesAPIView.as_view(), name='preset-routes'),
    path('seed-demo-data/', SeedDemoDataAPIView.as_view(), name='seed-demo-data'),

    # Accounts
    path('auth/register/', RegisterAPIView.as_view(), name='auth-register'),
    path('auth/login/', LoginAPIView.as_view(), name='auth-login'),
    path('auth/logout/', LogoutAPIView.as_view(), name='auth-logout'),
    path('auth/me/', MeAPIView.as_view(), name='auth-me'),
    path('user/location/', UpdateLocationAPIView.as_view(), name='user-location'),

    # Administration
    path('admin/users/', AdminUsersAPIView.as_view(), name='admin-users'),
    path('admin/users/<int:user_id>/', AdminUserDetailAPIView.as_view(), name='admin-user-detail'),
    path('admin/audit-logs/', AdminAuditLogsAPIView.as_view(), name='admin-audit-logs'),
    path('admin/metrics/', AdminMetricsAPIView.as_view(), name='admin-metrics'),
]
