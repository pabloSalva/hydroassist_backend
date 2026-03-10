from django.urls import path
from . import views

app_name = 'geo_emergency'

urlpatterns = [
    # API endpoints principales
    path('geo/nearby/', views.nearby_locations, name='nearby_locations'),
    path('geo/risk/', views.risk_assessment, name='risk_assessment'),
    path('risk-assessment/', views.risk_assessment, name='risk_assessment_alt'),  # Alias para frontend
    path('report/', views.EmergencyReportCreateView.as_view(), name='create_report'),
    path('reports/', views.EmergencyReportListView.as_view(), name='list_reports'),
    
    # Endpoint de estado del sistema (alias para compatibilidad)
    path('status/', views.system_status, name='system_status'),
    path('system-status/', views.system_status, name='system_status_alt'),
    
    # Endpoint de chat - comunicación con Flask
    path('chat/', views.chat_endpoint, name='chat'),
    
    # Endpoints para el mapa y datos geográficos
    path('map-data/', views.map_data, name='map_data'),
    path('shelters/near/', views.shelters_near, name='shelters_near'),
    path('risk-zones/', views.risk_zones_endpoint, name='risk_zones'),
    path('watersheds/', views.watersheds_endpoint, name='watersheds'),
    path('geo/watershed/', views.watershed_for_location, name='watershed_for_location'),

    # CRUD completo de cuencas
    path('cuencas/', views.WatershedListCreateView.as_view(), name='cuencas_list_create'),
    path('cuencas/<int:pk>/', views.WatershedDetailView.as_view(), name='cuenca_detail'),

    # CRUD completo de refugios
    path('refugios/', views.ShelterListCreateView.as_view(), name='refugios_list_create'),
    path('refugios/<int:pk>/', views.ShelterDetailView.as_view(), name='refugio_detail'),

    # CRUD completo de zonas de riesgo
    path('zonas-riesgo/', views.RiskZoneListCreateView.as_view(), name='zonas_riesgo_list_create'),
    path('zonas-riesgo/<int:pk>/', views.RiskZoneDetailView.as_view(), name='zona_riesgo_detail'),

    # CRUD completo de reportes de emergencia
    path('emergencias/', views.EmergencyReportListCreateView.as_view(), name='emergencias_list_create'),
    path('emergencias/<int:pk>/', views.EmergencyReportDetailView.as_view(), name='emergencia_detail'),
    
    # Endpoint para ubicación del usuario
    path('user-location/', views.user_location_endpoint, name='user_location'),
    
    # Endpoints adicionales para gestión
    path('shelters/', views.ShelterListView.as_view(), name='list_shelters'),
    path('alerts/', views.SystemAlertListView.as_view(), name='list_alerts'),
    
    # Alias del endpoint de reportes para el frontend
    path('emergency-reports/', views.EmergencyReportCreateView.as_view(), name='emergency_reports'),
]