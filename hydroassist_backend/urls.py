"""
URL configuration for hydroassist_backend project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from rest_framework.response import Response
from rest_framework.decorators import api_view

@api_view(['GET'])
def api_root(request):
    """Endpoint raíz de la API con información sobre endpoints disponibles"""
    return Response({
        'message': 'HydroAssist API - Sistema de Gestión de Emergencias Hídricas',
        'version': '1.0.0',
        'endpoints': {
            'geo': {
                'nearby': '/api/geo/nearby/?lat={lat}&lon={lon}&type={shelter|risk_zone|emergency|all}',
                'risk': '/api/geo/risk/?lat={lat}&lon={lon}'
            },
            'emergency': {
                'report': '/api/report/ (POST)',
                'reports': '/api/reports/ (GET)',
            },
            'system': {
                'status': '/api/status/',
                'shelters': '/api/shelters/',
                'alerts': '/api/alerts/'
            }
        }
    })

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', api_root, name='api_root'),
    path('api/', include('geo_emergency.urls')),
]
