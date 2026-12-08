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
    PushSubscriptionAPIView,
    NotifyNearbyDriversAPIView,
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
    PublicAccessRolesAPIView,
    AreaTypeViewSet,
    SiteSettingsAPIView,
    ZoneAccessRuleViewSet,
)
from .views_alerts import (
    AgentHeartbeatAPIView,
    AlertCapabilitiesAPIView,
    BeaconNodeDetailAPIView,
    BeaconNodeListCreateAPIView,
    BeaconNodeRotateKeyAPIView,
    BroadcastDetailAPIView,
    BroadcastEndAPIView,
    BroadcastListCreateAPIView,
    PublicActiveBroadcastsAPIView,
    PublicPushConfigAPIView,
    PublicPushSubscribeAPIView,
    PublicPushUnsubscribeAPIView,
    PublicZonesAPIView,
)

router = DefaultRouter()
router.register(r'zones', RestrictedZoneViewSet, basename='zone')
router.register(r'vehicles', VehicleViewSet, basename='vehicle')
router.register(r'violations', ViolationLogViewSet, basename='violation')
router.register(r'access/roles', AccessRoleViewSet, basename='access-role')
router.register(r'access/area-types', AreaTypeViewSet, basename='area-type')
router.register(r'access/rules', ZoneAccessRuleViewSet, basename='access-rule')

urlpatterns = [
    path('health/', HealthAPIView.as_view(), name='health'),
    path('vehicles/location/', VehicleLocationUpdateAPIView.as_view(), name='vehicle-location-update'),
    path('access/site/', SiteSettingsAPIView.as_view(), name='access-site'),
    path('access/matrix/', AccessMatrixAPIView.as_view(), name='access-matrix'),
    path('access/check/', AccessCheckAPIView.as_view(), name='access-check'),
    path('public/access-roles/', PublicAccessRolesAPIView.as_view(), name='public-access-roles'),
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
    path('user/push-subscribe/', PushSubscriptionAPIView.as_view(), name='user-push-subscribe'),
    path('notify/nearby-drivers/', NotifyNearbyDriversAPIView.as_view(), name='notify-nearby-drivers'),

    # Bystander alerts (operators)
    path('alerts/capabilities/', AlertCapabilitiesAPIView.as_view(), name='alert-capabilities'),
    path('broadcasts/', BroadcastListCreateAPIView.as_view(), name='broadcasts'),
    path('broadcasts/<int:broadcast_id>/', BroadcastDetailAPIView.as_view(), name='broadcast-detail'),
    path('broadcasts/<int:broadcast_id>/end/', BroadcastEndAPIView.as_view(), name='broadcast-end'),
    path('beacon-nodes/', BeaconNodeListCreateAPIView.as_view(), name='beacon-nodes'),
    path('beacon-nodes/<int:node_id>/', BeaconNodeDetailAPIView.as_view(), name='beacon-node-detail'),
    path('beacon-nodes/<int:node_id>/rotate-key/', BeaconNodeRotateKeyAPIView.as_view(), name='beacon-node-rotate'),
    path('agent/heartbeat/', AgentHeartbeatAPIView.as_view(), name='agent-heartbeat'),

    # Public (no account)
    path('public/broadcasts/active/', PublicActiveBroadcastsAPIView.as_view(), name='public-active-broadcasts'),
    path('public/zones/', PublicZonesAPIView.as_view(), name='public-zones'),
    path('public/push/config/', PublicPushConfigAPIView.as_view(), name='public-push-config'),
    path('public/push/subscribe/', PublicPushSubscribeAPIView.as_view(), name='public-push-subscribe'),
    path('public/push/unsubscribe/', PublicPushUnsubscribeAPIView.as_view(), name='public-push-unsubscribe'),

    # Administration
    path('admin/users/', AdminUsersAPIView.as_view(), name='admin-users'),
    path('admin/users/<int:user_id>/', AdminUserDetailAPIView.as_view(), name='admin-user-detail'),
    path('admin/audit-logs/', AdminAuditLogsAPIView.as_view(), name='admin-audit-logs'),
    path('admin/metrics/', AdminMetricsAPIView.as_view(), name='admin-metrics'),
]
