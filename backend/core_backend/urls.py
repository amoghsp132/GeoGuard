from django.contrib import admin
from django.urls import path, include

admin.site.site_header = 'GeoGuard administration'
admin.site.site_title = 'GeoGuard'

urlpatterns = [
    path('django-admin/', admin.site.urls),
    path('api/', include('tracking.urls')),
]
