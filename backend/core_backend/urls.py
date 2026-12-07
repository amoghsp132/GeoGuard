from django.contrib import admin
from django.urls import path, include

from tracking.views_alerts import bystander_alert_page, bystander_service_worker

admin.site.site_header = 'GeoGuard administration'
admin.site.site_title = 'GeoGuard'

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/', include('tracking.urls')),
    path('alert/', bystander_alert_page, name='bystander-alert'),
    path('alert/sw.js', bystander_service_worker, name='bystander-sw'),
]
