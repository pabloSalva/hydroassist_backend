from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.renderers import JSONRenderer, BrowsableAPIRenderer
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django.utils import timezone
from django.db.models import Q, F
from django.conf import settings
from django.contrib.gis.geos import Point
from django.contrib.gis.db.models.functions import Distance
from django.contrib.gis.measure import D  # para distancias
import math
import json

from .models import Shelter, RiskZone, EmergencyReport, SystemAlert, Watershed
from .serializers import (
    ShelterSerializer, ShelterListSerializer, RiskZoneSerializer,
    EmergencyReportSerializer, EmergencyReportGeoSerializer,
    SystemAlertSerializer, SystemAlertGeoSerializer,
    ChatbotLocationResponse, NearbySearchSerializer, RiskAssessmentSerializer,
    ChatMessageSerializer, ChatResponseSerializer, WatershedSerializer,
    WatershedCRUDSerializer, ShelterCRUDSerializer,
    RiskZoneCRUDSerializer, EmergencyReportCRUDSerializer
)


def calculate_distance(lat1, lon1, lat2, lon2):
    """
    Calcula la distancia entre dos puntos usando la fórmula de Haversine
    Retorna la distancia en kilómetros
    """
    R = 6371  # Radio de la Tierra en kilómetros
    
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    
    a = math.sin(delta_lat/2)**2 + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    
    return R * c


def point_in_polygon(lat, lon, polygon_coords):
    """
    Verifica si un punto está dentro de un polígono usando el algoritmo de ray casting
    polygon_coords debe ser una lista de [lon, lat] pares
    """
    if not polygon_coords or len(polygon_coords) < 3:
        return False
    
    x, y = lon, lat
    n = len(polygon_coords)
    inside = False
    
    p1x, p1y = polygon_coords[0]
    for i in range(1, n + 1):
        p2x, p2y = polygon_coords[i % n]
        if y > min(p1y, p2y):
            if y <= max(p1y, p2y):
                if x <= max(p1x, p2x):
                    if p1y != p2y:
                        xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                    if p1x == p2x or x <= xinters:
                        inside = not inside
        p1x, p1y = p2x, p2y
    
    return inside


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


@api_view(['GET', 'POST'])
def nearby_locations(request):
    """
    Endpoint para buscar ubicaciones cercanas
    GET:  /api/geo/nearby/?lat=-34.6118&lon=-58.3960&type=shelter&radius=5
    POST: /api/geo/nearby/ con body {"lat": -34.6118, "lng": -58.3960, "type": "shelter", "radius": 5}
    """
    # Aceptar datos de GET query params o POST body
    if request.method == 'POST':
        # Normalizar 'lng' a 'lon' si viene del frontend
        data = request.data.copy()
        if 'lng' in data and 'lon' not in data:
            data['lon'] = data['lng']
        serializer = NearbySearchSerializer(data=data)
    else:
        serializer = NearbySearchSerializer(data=request.GET)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    data = serializer.validated_data
    search_lat = data['lat']
    search_lon = data['lon']
    radius_km = data.get('radius', 5.0)
    location_type = data.get('type', 'shelter')
    
    response_data = {
        'query': {
            'lat': search_lat,
            'lon': search_lon,
            'radius_km': radius_km,
            'type': location_type
        },
        'results': []
    }
    
    if location_type in ['shelter', 'all']:
        # Buscar refugios cercanos usando PostGIS ST_DWithin
        user_point = Point(search_lon, search_lat, srid=4326)
        
        # Usar ST_DWithin: buscar dentro de un radio en grados (aproximado)
        # 1 grado ≈ 111 km, entonces radio_km/111 da los grados
        radius_degrees = radius_km / 111.0
        
        # Consulta PostGIS con distancia calculada
        nearby_shelters = Shelter.objects.filter(
            is_active=True,
            location__dwithin=(user_point, radius_degrees)
        ).annotate(
            distance=Distance('location', user_point)
        ).order_by('distance')[:10]
        
        # Convertir distancia de grados a kilómetros
        for shelter in nearby_shelters:
            shelter.distance = shelter.distance.km
        
        shelter_data = ShelterListSerializer(nearby_shelters, many=True).data
        response_data['results'].append({
            'type': 'shelters',
            'count': len(shelter_data),
            'data': shelter_data
        })
    
    if location_type in ['risk_zone', 'all']:
        # Buscar zonas de riesgo que contengan el punto O estén cercanas
        user_point = Point(search_lon, search_lat, srid=4326)
        radius_degrees = radius_km / 111.0
        
        # Usar ST_Contains + ST_DWithin: encontrar polígonos que contengan
        # el punto o cuyo borde esté dentro del radio de búsqueda
        risk_zones = RiskZone.objects.filter(
            is_active=True
        ).filter(
            Q(area__contains=user_point) | Q(area__dwithin=(user_point, radius_degrees))
        ).distinct()
        
        risk_data = RiskZoneSerializer(risk_zones, many=True).data
        response_data['results'].append({
            'type': 'risk_zones',
            'count': len(risk_data),
            'data': risk_data
        })
    
    if location_type in ['emergency', 'all']:
        # Buscar reportes de emergencia recientes cercanos usando PostGIS ST_DWithin
        user_point = Point(search_lon, search_lat, srid=4326)
        radius_degrees = radius_km / 111.0
        
        nearby_reports = EmergencyReport.objects.filter(
            created_at__gte=timezone.now() - timezone.timedelta(days=7),
            location__dwithin=(user_point, radius_degrees)
        ).annotate(
            distance=Distance('location', user_point)
        ).order_by('distance')[:10]
        
        # Convertir distancia de grados a kilómetros
        for report in nearby_reports:
            report.distance = report.distance.km
        
        report_data = EmergencyReportGeoSerializer(nearby_reports, many=True).data
        response_data['results'].append({
            'type': 'emergency_reports',
            'count': len(report_data),
            'data': report_data
        })
    
    return Response(response_data)


@api_view(['GET', 'POST'])
def risk_assessment(request):
    """
    Endpoint para evaluar riesgo en una ubicación
    GET:  /api/geo/risk/?lat=-34.6118&lon=-58.3960
    POST: /api/risk-assessment/ con body {"lat": -34.6118, "lng": -58.3960}
    """
    # Aceptar datos de GET query params o POST body
    if request.method == 'POST':
        # Normalizar 'lng' a 'lon' si viene del frontend
        data = request.data.copy()
        if 'lng' in data and 'lon' not in data:
            data['lon'] = data['lng']
        serializer = RiskAssessmentSerializer(data=data)
    else:
        serializer = RiskAssessmentSerializer(data=request.GET)
    
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    data = serializer.validated_data
    search_lat = data['lat']
    search_lon = data['lon']
    
    # Crear punto PostGIS
    user_point = Point(search_lon, search_lat, srid=4326)
    
    # Buscar zonas de riesgo: primero las que contengan el punto, luego las cercanas
    risk_zones_containing = list(RiskZone.objects.filter(
        is_active=True,
        area__contains=user_point
    ))
    
    # También buscar zonas de riesgo cercanas (dentro de 5km) que no contengan el punto
    nearby_radius_degrees = 5.0 / 111.0  # 5km en grados
    risk_zones_nearby = list(RiskZone.objects.filter(
        is_active=True,
        area__dwithin=(user_point, nearby_radius_degrees)
    ).exclude(
        area__contains=user_point
    ))
    
    # Combinar: primero las que contienen el punto, luego las cercanas
    risk_zones = risk_zones_containing + risk_zones_nearby
    is_inside_zone = len(risk_zones_containing) > 0
    
    # Buscar reportes de emergencia recientes en el área (2km) usando PostGIS
    radius_degrees = 2.0 / 111.0  # 2km convertido a grados
    recent_reports_count = EmergencyReport.objects.filter(
        created_at__gte=timezone.now() - timezone.timedelta(days=30),
        status__in=['pending', 'in_progress'],
        location__dwithin=(user_point, radius_degrees)
    ).count()
    
    # Determinar nivel de riesgo general
    risk_level = 'low'
    risk_description = 'Zona de bajo riesgo'
    
    if risk_zones:
        # Ordenar por nivel de riesgo (crítico > alto > medio > bajo)
        risk_order = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
        risk_zones.sort(key=lambda x: risk_order.get(x.risk_level, 0), reverse=True)
        
        highest_risk = risk_zones[0]
        
        if is_inside_zone:
            risk_level = highest_risk.risk_level
            risk_description = f"Te encuentras DENTRO de una zona de riesgo {highest_risk.get_risk_level_display().lower()}: {highest_risk.description}"
        else:
            # Cerca pero no dentro: nivel un grado menor
            level_downgrade = {'critical': 'high', 'high': 'medium', 'medium': 'low', 'low': 'low'}
            risk_level = level_downgrade.get(highest_risk.risk_level, 'low')
            risk_description = f"Estás cerca de una zona de riesgo {highest_risk.get_risk_level_display().lower()}: {highest_risk.description}"
    
    # Ajustar por reportes recientes
    if recent_reports_count > 0:
        if risk_level == 'low':
            risk_level = 'medium'
        risk_description += f" ({recent_reports_count} reportes recientes en el área)"
    
    response_data = {
        'query': {
            'lat': search_lat,
            'lon': search_lon
        },
        'risk_assessment': {
            'level': risk_level,
            'description': risk_description,
            'risk_zones': RiskZoneSerializer(risk_zones, many=True).data,
            'recent_reports_count': recent_reports_count
        }
    }
    
    return Response(response_data)


class EmergencyReportCreateView(generics.CreateAPIView):
    """Vista para crear reportes de emergencia"""
    queryset = EmergencyReport.objects.all()
    serializer_class = EmergencyReportSerializer
    
    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        if response.status_code == status.HTTP_201_CREATED:
            # Agregar mensaje de confirmación
            response.data['message'] = 'Reporte de emergencia creado exitosamente'
        return response


class EmergencyReportListView(generics.ListAPIView):
    """Vista para listar reportes de emergencia"""
    queryset = EmergencyReport.objects.all()
    serializer_class = EmergencyReportSerializer
    pagination_class = StandardResultsSetPagination
    
    def get_queryset(self):
        queryset = super().get_queryset()
        
        # Filtros opcionales
        event_type = self.request.query_params.get('event_type')
        severity = self.request.query_params.get('severity')
        status_filter = self.request.query_params.get('status')
        
        if event_type:
            queryset = queryset.filter(event_type=event_type)
        if severity:
            queryset = queryset.filter(severity=severity)
        if status_filter:
            queryset = queryset.filter(status=status_filter)
        
        return queryset


@api_view(['GET'])
def system_status(request):
    """
    Endpoint para obtener el estado del sistema
    /api/status/
    """
    # Alertas activas
    active_alerts = SystemAlert.objects.filter(
        is_active=True,
        start_time__lte=timezone.now()
    ).filter(
        Q(end_time__isnull=True) | Q(end_time__gte=timezone.now())
    ).order_by('-priority', '-created_at')
    
    # Estadísticas de reportes recientes
    recent_reports = EmergencyReport.objects.filter(
        created_at__gte=timezone.now() - timezone.timedelta(days=7)
    )
    
    pending_reports = recent_reports.filter(status='pending').count()
    high_severity_reports = recent_reports.filter(severity__in=['high', 'critical']).count()
    
    # Estado general del sistema
    system_health = 'normal'
    if active_alerts.filter(priority='emergency').exists():
        system_health = 'emergency'
    elif active_alerts.filter(priority='alert').exists() or high_severity_reports > 5:
        system_health = 'warning'
    elif active_alerts.filter(priority='warning').exists() or pending_reports > 10:
        system_health = 'caution'
    
    response_data = {
        'system_health': system_health,
        'timestamp': timezone.now().isoformat(),
        'statistics': {
            'active_alerts': active_alerts.count(),
            'pending_reports': pending_reports,
            'high_severity_reports': high_severity_reports,
            'total_shelters': Shelter.objects.filter(is_active=True).count(),
            'available_shelters': Shelter.objects.filter(
                is_active=True, 
                current_occupancy__lt=F('capacity')
            ).count()
        },
        'active_alerts': SystemAlertSerializer(active_alerts[:5], many=True).data,
        'recent_reports': EmergencyReportSerializer(
            recent_reports.order_by('-created_at')[:5], 
            many=True
        ).data
    }
    
    return Response(response_data)


# Vistas adicionales para el admin/gestión
class ShelterListView(generics.ListAPIView):
    """Vista para listar refugios"""
    queryset = Shelter.objects.filter(is_active=True)
    serializer_class = ShelterSerializer
    pagination_class = StandardResultsSetPagination


class SystemAlertListView(generics.ListAPIView):
    """Vista para listar alertas del sistema"""
    queryset = SystemAlert.objects.filter(is_active=True)
    serializer_class = SystemAlertSerializer
    pagination_class = StandardResultsSetPagination


@api_view(['POST'])
def chat_endpoint(request):
    """
    Endpoint principal para el chat - comunica con Rasa Server
    
    Arquitectura:
    1. Recibe mensaje + user_location del frontend
    2. Envía el mensaje a Rasa con user_location como metadata
    3. Rasa interpreta la intención y ejecuta acciones que consultan
       a los endpoints de Django (geo/risk/, geo/nearby/, etc.) con las
       coordenadas correctas recibidas via metadata
    4. Rasa retorna la respuesta en lenguaje natural con datos geo reales
    5. Django retorna la respuesta de Rasa al frontend
    6. Solo si Rasa no está disponible, Django hace consultas PostGIS directas
       como fallback
    """
    from django.conf import settings as django_settings
    import requests as http_requests
    from .serializers import ChatMessageSerializer, ChatResponseSerializer
    import uuid
    import logging
    
    logger = logging.getLogger(__name__)
    
    # Validar datos de entrada
    serializer = ChatMessageSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({
            'error': 'Datos de entrada inválidos',
            'details': serializer.errors
        }, status=status.HTTP_400_BAD_REQUEST)
    
    validated_data = serializer.validated_data
    message = validated_data['message']
    user_location = validated_data.get('user_location')
    
    # Generar sender_id único para la sesión
    sender_id = request.session.get('chat_session_id')
    if not sender_id:
        sender_id = str(uuid.uuid4())
        request.session['chat_session_id'] = sender_id
    
    # --- PASO 1: Enviar mensaje a Rasa con coordenadas como metadata ---
    # Rasa recibe las coordenadas y sus acciones consultan los endpoints de Django
    # (geo/risk/, geo/nearby/, etc.) con las coordenadas correctas.
    rasa_message = None
    rasa_available = False
    try:
        rasa_url = getattr(django_settings, 'RASA_SERVER_URL', 'http://localhost:5005')
        
        # Construir payload para Rasa incluyendo user_location como metadata
        rasa_payload = {
            "sender": sender_id,
            "message": message,
        }
        if user_location:
            rasa_payload["metadata"] = {
                "user_location": {
                    "lat": float(user_location['lat']),
                    "lng": float(user_location['lng']),
                    "lon": float(user_location['lng']),  # Rasa actions usan 'lon'
                }
            }
        
        chatbot_response = http_requests.post(
            f"{rasa_url}/webhooks/rest/webhook",
            json=rasa_payload,
            timeout=30,
            headers={'Content-Type': 'application/json'}
        )
        logger.info(f"Rasa response status: {chatbot_response.status_code}")
        
        if chatbot_response.status_code == 200:
            rasa_available = True
            chatbot_data = chatbot_response.json()
            bot_messages = [msg['text'] for msg in chatbot_data if 'text' in msg]
            print(f"Rasa bot messages: {bot_messages}")
            
            # Filtrar solo mensajes de error de conexión de las acciones
            # (cuando la acción no pudo conectarse a Django API)
            filtered_messages = []
            error_patterns = [
                'No pude conectarme al servidor',
                'Ocurrió un error inesperado',
                'Ocurrió un error procesando',
            ]
            for msg in bot_messages:
                if not any(pattern in msg for pattern in error_patterns):
                    filtered_messages.append(msg)
            
            rasa_message = '\n\n'.join(filtered_messages) if filtered_messages else None
    except http_requests.RequestException as e:
        logger.warning(f"Rasa unavailable: {e}")
    
    # --- PASO 2: Fallback PostGIS directo (solo si Rasa no está disponible) ---
    geo_data = {}
    fallback_message = None
    
    if not rasa_available and user_location:
        # Rasa no respondió; hacer consultas PostGIS directas como fallback
        lat = float(user_location['lat'])
        lng = float(user_location['lng'])
        user_point = Point(lng, lat, srid=4326)
        
        logger.info(f"Rasa no disponible, usando fallback PostGIS para lat={lat}, lng={lng}")
        
        # Evaluación de riesgo básica
        risk_zones_containing = list(RiskZone.objects.filter(
            is_active=True,
            area__contains=user_point
        ))
        nearby_radius = 5.0 / 111.0
        risk_zones_nearby = list(RiskZone.objects.filter(
            is_active=True,
            area__dwithin=(user_point, nearby_radius)
        ).exclude(
            area__contains=user_point
        ))
        risk_zones = risk_zones_containing + risk_zones_nearby
        
        if risk_zones:
            risk_order = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
            risk_zones.sort(key=lambda x: risk_order.get(x.risk_level, 0), reverse=True)
            highest = risk_zones[0]
            is_inside = len(risk_zones_containing) > 0
            
            fallback_message = f"📍 Evaluación de riesgo para tu ubicación:\n\n"
            if is_inside:
                fallback_message += f"🚨 Nivel: {highest.risk_level.upper()}\n"
                fallback_message += f"📝 Te encuentras DENTRO de una zona de riesgo {highest.get_risk_level_display().lower()}: {highest.description}\n"
            else:
                level_downgrade = {'critical': 'high', 'high': 'medium', 'medium': 'low', 'low': 'low'}
                adjusted = level_downgrade.get(highest.risk_level, 'low')
                fallback_message += f"⚠️ Nivel: {adjusted.upper()}\n"
                fallback_message += f"📝 Estás cerca de una zona de riesgo {highest.get_risk_level_display().lower()}: {highest.description}\n"
            geo_data['type'] = 'risk_zones'
            geo_data['center'] = {'lat': lat, 'lng': lng}
        else:
            fallback_message = "📍 Evaluación de riesgo para tu ubicación:\n\n"
            fallback_message += "✅ Nivel: BAJO\n"
            fallback_message += "📝 No se encontraron zonas de riesgo activas en tu ubicación ni en las cercanías.\n"
            fallback_message += "\nTu zona no presenta alertas en este momento."
            geo_data['center'] = {'lat': lat, 'lng': lng}
        
        # Buscar refugios cercanos como complemento
        radius_degrees = 10.0 / 111.0
        nearby_shelters = Shelter.objects.filter(
            is_active=True,
            location__dwithin=(user_point, radius_degrees)
        ).annotate(
            distance=Distance('location', user_point)
        ).order_by('distance')[:5]
        
        if nearby_shelters:
            fallback_message += f"\n\n🏠 Encontré {len(nearby_shelters)} refugio{'s' if len(nearby_shelters) != 1 else ''} cercano{'s' if len(nearby_shelters) != 1 else ''}:\n\n"
            geojson_features = []
            for i, shelter in enumerate(nearby_shelters, 1):
                dist_km = shelter.distance.km
                avail = "🟢 Disponible" if shelter.is_available else "🔴 Lleno"
                pct = shelter.availability_percentage
                fallback_message += f"{i}. **{shelter.name}**\n"
                fallback_message += f"   📍 {shelter.address}\n"
                fallback_message += f"   👥 Capacidad: {shelter.capacity} personas\n"
                fallback_message += f"   📊 {avail} ({pct:.0f}% disponible)\n"
                if shelter.contact_phone:
                    fallback_message += f"   📞 {shelter.contact_phone}\n"
                fallback_message += f"   📏 {dist_km:.1f} km de distancia\n\n"
                geojson_features.append({
                    'type': 'Feature',
                    'properties': {'name': shelter.name, 'capacity': shelter.capacity, 'available': shelter.is_available},
                    'geometry': {'type': 'Point', 'coordinates': [shelter.longitude, shelter.latitude]}
                })
            geo_data['geojson'] = geojson_features
    
    # --- PASO 3: Construir respuesta final ---
    # Prioridad: respuesta de Rasa > fallback PostGIS > mensaje genérico
    if rasa_message:
        final_message = rasa_message
    elif fallback_message:
        final_message = fallback_message
    else:
        final_message = 'Lo siento, no pude procesar tu consulta. ¿Podrías reformularla?'
    
    response_data = {
        'message': final_message,
        'response': final_message,
    }
    response_data.update(geo_data)
    
    # Validar y enviar
    response_serializer = ChatResponseSerializer(data=response_data)
    if response_serializer.is_valid():
        return Response(response_serializer.validated_data, status=status.HTTP_200_OK)
    else:
        return Response({
            'message': final_message,
            'response': final_message
        }, status=status.HTTP_200_OK)


@api_view(['GET'])
def map_data(request):
    """
    Endpoint para obtener todos los datos del mapa
    """
    try:
        # Obtener refugios activos
        shelters = Shelter.objects.filter(is_active=True)
        shelters_geojson = []
        for shelter in shelters:
            shelters_geojson.append({
                'type': 'Feature',
                'properties': {
                    'name': shelter.name,
                    'capacity': shelter.capacity,
                    'available': shelter.available_capacity > 0,
                    'address': getattr(shelter, 'address', ''),
                    'id': shelter.id
                },
                'geometry': {
                    'type': 'Point',
                    'coordinates': [shelter.longitude, shelter.latitude]
                }
            })
        
        # Obtener zonas de riesgo
        risk_zones = RiskZone.objects.filter(is_active=True)
        risk_zones_geojson = []
        for zone in risk_zones:
            risk_zones_geojson.append({
                'type': 'Feature',
                'properties': {
                    'name': zone.name,
                    'level': zone.risk_level,
                    'description': getattr(zone, 'description', ''),
                    'id': zone.id
                },
                'geometry': {
                    'type': 'Point',  # Simplificado - ajustar según tu modelo
                    'coordinates': [zone.longitude, zone.latitude] if hasattr(zone, 'longitude') else [0, 0]
                }
            })
        
        # Obtener reportes de emergencia recientes
        recent_reports = EmergencyReport.objects.filter(
            is_active=True,
            created_at__gte=timezone.now() - timezone.timedelta(hours=24)
        )
        emergency_reports_geojson = []
        for report in recent_reports:
            emergency_reports_geojson.append({
                'type': 'Feature',
                'properties': {
                    'severity': report.severity,
                    'description': report.description,
                    'reported_at': report.created_at.isoformat(),
                    'id': report.id
                },
                'geometry': {
                    'type': 'Point',
                    'coordinates': [report.longitude, report.latitude]
                }
            })
        
        return Response({
            'shelters': shelters_geojson,
            'riskZones': risk_zones_geojson,
            'emergencyReports': emergency_reports_geojson
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response({
            'error': 'Error obteniendo datos del mapa',
            'details': str(e) if settings.DEBUG else 'Error interno'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def shelters_near(request):
    """
    Endpoint para obtener refugios cercanos a una ubicación
    """
    try:
        lat = float(request.data.get('lat', 0))
        lng = float(request.data.get('lng', 0))
        radius = float(request.data.get('radius', 10))  # 10km por defecto
        
        if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
            return Response({
                'error': 'Coordenadas inválidas'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        nearby_shelters = []
        shelters = Shelter.objects.filter(is_active=True)
        
        for shelter in shelters:
            distance = calculate_distance(lat, lng, shelter.latitude, shelter.longitude)
            if distance <= radius:
                nearby_shelters.append({
                    'type': 'Feature',
                    'properties': {
                        'name': shelter.name,
                        'capacity': shelter.capacity,
                        'available_capacity': shelter.available_capacity,
                        'distance': round(distance, 2),
                        'address': getattr(shelter, 'address', ''),
                        'id': shelter.id
                    },
                    'geometry': {
                        'type': 'Point',
                        'coordinates': [shelter.longitude, shelter.latitude]
                    }
                })
        
        # Ordenar por distancia
        nearby_shelters.sort(key=lambda x: x['properties']['distance'])
        
        return Response({
            'shelters': nearby_shelters,
            'center': {'lat': lat, 'lng': lng},
            'count': len(nearby_shelters)
        }, status=status.HTTP_200_OK)
    
    except (ValueError, TypeError):
        return Response({
            'error': 'Parámetros inválidos'
        }, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return Response({
            'error': 'Error buscando refugios cercanos',
            'details': str(e) if settings.DEBUG else 'Error interno'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def risk_zones_endpoint(request):
    """
    Endpoint para obtener zonas de riesgo con geometría PostGIS
    """
    try:
        zones = RiskZone.objects.filter(is_active=True)
        
        # Usar serializer con paginación
        paginator = PageNumberPagination()
        paginator.page_size = 100  # Zonas de riesgo son menos que refugios
        result_page = paginator.paginate_queryset(zones, request)
        
        serializer = RiskZoneSerializer(result_page, many=True)
        
        return paginator.get_paginated_response(serializer.data)
    
    except Exception as e:
        return Response({
            'error': 'Error obteniendo zonas de riesgo',
            'details': str(e) if settings.DEBUG else 'Error interno'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def user_location_endpoint(request):
    """
    Endpoint para recibir ubicación del usuario (para estadísticas)
    """
    try:
        lat = float(request.data.get('lat', 0))
        lng = float(request.data.get('lng', 0))
        timestamp = request.data.get('timestamp')
        
        # Aquí puedes guardar la ubicación en un modelo de estadísticas
        # Por ahora solo retornamos confirmación
        
        return Response({
            'message': 'Ubicación recibida',
            'lat': lat,
            'lng': lng
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        return Response({
            'error': 'Error procesando ubicación',
            'details': str(e) if settings.DEBUG else 'Error interno'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET', 'POST'])
def watershed_for_location(request):
    """
    Endpoint para determinar en qué cuenca hidrográfica se encuentra una ubicación
    GET:  /api/geo/watershed/?lat=-34.6118&lon=-58.3960
    POST: /api/geo/watershed/ con body {"lat": -34.6118, "lng": -58.3960}
    """
    try:
        # Aceptar tanto GET como POST
        if request.method == 'POST':
            data = request.data.copy()
            if 'lng' in data and 'lon' not in data:
                data['lon'] = data['lng']
            lat = float(data.get('lat', 0))
            lon = float(data.get('lon', 0))
        else:
            lat = float(request.GET.get('lat', 0))
            lon = float(request.GET.get('lon', 0))
        
        if not (-90 <= lat <= 90) or not (-180 <= lon <= 180):
            return Response({
                'error': 'Coordenadas inválidas'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        # Crear punto PostGIS
        user_point = Point(lon, lat, srid=4326)
        
        # Buscar cuenca que contenga el punto usando PostGIS ST_Contains
        watershed = Watershed.objects.filter(
            is_active=True,
            area__contains=user_point
        ).first()
        
        if watershed:
            serializer = WatershedSerializer(watershed)
            return Response({
                'query': {'lat': lat, 'lon': lon},
                'watershed': serializer.data,
                'found': True,
                'geojson': {
                    'type': 'Feature',
                    'properties': {
                        'nombre': watershed.nombre,
                        'tipo': watershed.tipo,
                        'superficie_km2': watershed.superficie_km2,
                        'municipios': watershed.municipios
                    },
                    'geometry': watershed.area_geojson
                }
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                'query': {'lat': lat, 'lon': lon},
                'watershed': None,
                'found': False,
                'message': 'No se encontró una cuenca hidrográfica para esta ubicación'
            }, status=status.HTTP_200_OK)
    
    except (ValueError, TypeError):
        return Response({
            'error': 'Parámetros inválidos'
        }, status=status.HTTP_400_BAD_REQUEST)
    except Exception as e:
        return Response({
            'error': 'Error determinando cuenca',
            'details': str(e) if settings.DEBUG else 'Error interno'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET', 'POST'])
def watersheds_endpoint(request):
    """
    Endpoint para obtener y crear cuencas hidrográficas
    GET: Lista todas las cuencas
    POST: Crea una nueva cuenca con coordenadas manuales
    """
    if request.method == 'GET':
        try:
            watersheds = Watershed.objects.filter(is_active=True)
            
            paginator = PageNumberPagination()
            paginator.page_size = 50
            result_page = paginator.paginate_queryset(watersheds, request)
            
            serializer = WatershedSerializer(result_page, many=True)
            
            return paginator.get_paginated_response(serializer.data)
        
        except Exception as e:
            return Response({
                'error': 'Error obteniendo cuencas',
                'details': str(e) if settings.DEBUG else 'Error interno'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    elif request.method == 'POST':
        """
        Crear cuenca con coordenadas manuales
        Body ejemplo:
        {
            "nombre": "Cuenca Arroyo Nuevo",
            "coordinates": [[-57.9, -34.9], [-57.8, -34.9], [-57.8, -35.0], [-57.9, -35.0], [-57.9, -34.9]],
            "pendiente_media": 1.5,
            "superficie_km2": 25.3,
            "municipios": ["La Plata"],
            "tipo": "urbana",
            "observaciones": "Nueva cuenca agregada manualmente"
        }
        """
        try:
            from django.contrib.gis.geos import Polygon as GEOSPolygon
            
            data = request.data
            coordinates = data.get('coordinates')
            
            if not coordinates or not isinstance(coordinates, list):
                return Response({
                    'error': 'Se requieren coordenadas válidas',
                    'details': 'Formato: [[lng, lat], [lng, lat], ...]'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Verificar que el polígono esté cerrado
            if coordinates[0] != coordinates[-1]:
                coordinates.append(coordinates[0])
            
            # Crear polígono PostGIS
            try:
                polygon = GEOSPolygon(coordinates, srid=4326)
            except Exception as geom_error:
                return Response({
                    'error': 'Error creando geometría',
                    'details': str(geom_error)
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Crear cuenca
            watershed = Watershed.objects.create(
                nombre=data.get('nombre', 'Nueva Cuenca'),
                area=polygon,
                pendiente_media=data.get('pendiente_media'),
                superficie_km2=data.get('superficie_km2'),
                municipios=data.get('municipios', []),
                tipo=data.get('tipo', ''),
                observaciones=data.get('observaciones', ''),
                is_active=True
            )
            
            serializer = WatershedSerializer(watershed)
            
            return Response({
                'message': 'Cuenca creada exitosamente',
                'data': serializer.data
            }, status=status.HTTP_201_CREATED)
        
        except Exception as e:
            return Response({
                'error': 'Error creando cuenca',
                'details': str(e) if settings.DEBUG else 'Error interno'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# ---------------------------------------------------------------------------
# CRUD completo de cuencas  →  /api/cuencas/  y  /api/cuencas/<pk>/
# ---------------------------------------------------------------------------

class WatershedListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/cuencas/           → lista paginada de cuencas
    POST /api/cuencas/           → crea una nueva cuenca

    Parámetros de query:
      ?all=true   incluye cuencas inactivas (is_active=False)
      ?search=    filtra por nombre (case-insensitive)

    Cuerpo del POST (JSON):
    {
        "nombre": "Cuenca Arroyo Nuevo",
        "pendiente_media": 1.5,
        "superficie_km2": 25.3,
        "municipios": ["La Plata"],
        "tipo": "urbana",
        "observaciones": "Descripción opcional",
        "is_active": true,

        // Opción A – lista de [lng, lat]:
        "coordinates": [[-57.9, -34.9], [-57.8, -34.9], [-57.8, -35.0],
                        [-57.9, -35.0], [-57.9, -34.9]],

        // Opción B – GeoJSON Polygon completo:
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[-57.9, -34.9], [-57.8, -34.9], ...]]
        }
    }
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    serializer_class = WatershedCRUDSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        include_all = self.request.query_params.get('all', '').lower() == 'true'
        search = self.request.query_params.get('search', '').strip()
        qs = Watershed.objects.all() if include_all else Watershed.objects.filter(is_active=True)
        if search:
            qs = qs.filter(nombre__icontains=search)
        return qs.order_by('nombre')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        watershed = serializer.save()
        return Response({
            'message': 'Cuenca creada exitosamente.',
            'data': self.get_serializer(watershed).data
        }, status=status.HTTP_201_CREATED)


class WatershedDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/cuencas/<id>/    → detalle de una cuenca
    PUT    /api/cuencas/<id>/    → reemplaza la cuenca completa
    PATCH  /api/cuencas/<id>/    → actualiza campos parcialmente
    DELETE /api/cuencas/<id>/    → elimina la cuenca permanentemente

    En PUT/PATCH se pueden pasar los mismos campos que en el POST de creación.
    La geometría es opcional en PATCH; si se omite, se conserva la existente.
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    queryset = Watershed.objects.all()
    serializer_class = WatershedCRUDSerializer

    def get_serializer(self, *args, **kwargs):
        # PATCH → partial=True
        if self.request.method == 'PATCH':
            kwargs.setdefault('partial', True)
        return super().get_serializer(*args, **kwargs)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        watershed = serializer.save()
        return Response({
            'message': 'Cuenca actualizada exitosamente.',
            'data': self.get_serializer(watershed).data
        })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        nombre = instance.nombre
        instance.delete()
        return Response({
            'message': f"Cuenca '{nombre}' eliminada correctamente."
        }, status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# CRUD Refugios  →  /api/refugios/  y  /api/refugios/<pk>/
# ---------------------------------------------------------------------------

class ShelterListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/refugios/     → lista paginada de refugios
    POST /api/refugios/     → crear un nuevo refugio

    Cuerpo del POST:
    {
        "name": "Escuela N° 42",
        "address": "Calle 7 N° 1234, La Plata",
        "lat": -34.9205,
        "lng": -57.9536,
        "capacity": 200,
        "current_occupancy": 0,
        "contact_phone": "0221-123456",
        "is_active": true
    }
    Filtros de query: ?all=true  ?search=<nombre>
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    serializer_class = ShelterCRUDSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        include_all = self.request.query_params.get('all', '').lower() == 'true'
        search = self.request.query_params.get('search', '').strip()
        qs = Shelter.objects.all() if include_all else Shelter.objects.filter(is_active=True)
        if search:
            qs = qs.filter(name__icontains=search)
        return qs.order_by('name')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Refugio creado exitosamente.',
            'data': self.get_serializer(obj).data
        }, status=status.HTTP_201_CREATED)


class ShelterDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/refugios/<id>/
    PUT    /api/refugios/<id>/
    PATCH  /api/refugios/<id>/
    DELETE /api/refugios/<id>/
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    queryset = Shelter.objects.all()
    serializer_class = ShelterCRUDSerializer

    def get_serializer(self, *args, **kwargs):
        if self.request.method == 'PATCH':
            kwargs.setdefault('partial', True)
        return super().get_serializer(*args, **kwargs)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Refugio actualizado exitosamente.',
            'data': self.get_serializer(obj).data
        })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        name = instance.name
        instance.delete()
        return Response({'message': f"Refugio '{name}' eliminado correctamente."},
                        status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# CRUD Zonas de Riesgo  →  /api/zonas-riesgo/  y  /api/zonas-riesgo/<pk>/
# ---------------------------------------------------------------------------

class RiskZoneListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/zonas-riesgo/     → lista paginada de zonas de riesgo
    POST /api/zonas-riesgo/     → crear una nueva zona

    Cuerpo del POST:
    {
        "name": "Zona Inundable Arroyo del Gato",
        "risk_level": "high",           // low | medium | high | critical
        "description": "Área inundable en eventos > 50mm/h",
        "cuenca": "Arroyo del Gato",
        "poblacion_aprox": 15000,
        "is_active": true,
        // Opción A:
        "coordinates": [[-57.94, -34.92], [-57.93, -34.92], ...],
        // Opción B:
        "geometry": {"type": "Polygon", "coordinates": [[...]]}
    }
    Filtros de query: ?all=true  ?search=<nombre>  ?risk_level=high
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    serializer_class = RiskZoneCRUDSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        include_all = self.request.query_params.get('all', '').lower() == 'true'
        search = self.request.query_params.get('search', '').strip()
        risk_level = self.request.query_params.get('risk_level', '').strip()
        qs = RiskZone.objects.all() if include_all else RiskZone.objects.filter(is_active=True)
        if search:
            qs = qs.filter(name__icontains=search)
        if risk_level:
            qs = qs.filter(risk_level=risk_level)
        return qs.order_by('name')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Zona de riesgo creada exitosamente.',
            'data': self.get_serializer(obj).data
        }, status=status.HTTP_201_CREATED)


class RiskZoneDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/zonas-riesgo/<id>/
    PUT    /api/zonas-riesgo/<id>/
    PATCH  /api/zonas-riesgo/<id>/
    DELETE /api/zonas-riesgo/<id>/
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    queryset = RiskZone.objects.all()
    serializer_class = RiskZoneCRUDSerializer

    def get_serializer(self, *args, **kwargs):
        if self.request.method == 'PATCH':
            kwargs.setdefault('partial', True)
        return super().get_serializer(*args, **kwargs)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Zona de riesgo actualizada exitosamente.',
            'data': self.get_serializer(obj).data
        })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        name = instance.name
        instance.delete()
        return Response({'message': f"Zona de riesgo '{name}' eliminada correctamente."},
                        status=status.HTTP_200_OK)


# ---------------------------------------------------------------------------
# CRUD Reportes de Emergencia  →  /api/emergencias/  y  /api/emergencias/<pk>/
# ---------------------------------------------------------------------------

class EmergencyReportListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/emergencias/     → lista paginada de reportes
    POST /api/emergencias/     → crear un nuevo reporte

    Cuerpo del POST:
    {
        "event_type": "flood",        // flood | drought | contamination | infrastructure | other
        "severity": "high",           // low | medium | high | critical
        "status": "pending",          // pending | in_progress | resolved | closed
        "lat": -34.9205,
        "lng": -57.9536,
        "address": "Calle 7 N° 1234",
        "description": "Anegamiento de calzada",
        "reporter_name": "Juan Pérez",
        "reporter_phone": "0221-9999999",
        "reporter_email": "juan@mail.com"
    }
    Filtros de query: ?event_type=flood  ?severity=high  ?status=pending
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    serializer_class = EmergencyReportCRUDSerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = EmergencyReport.objects.all()
        event_type = self.request.query_params.get('event_type', '').strip()
        severity = self.request.query_params.get('severity', '').strip()
        report_status = self.request.query_params.get('status', '').strip()
        if event_type:
            qs = qs.filter(event_type=event_type)
        if severity:
            qs = qs.filter(severity=severity)
        if report_status:
            qs = qs.filter(status=report_status)
        return qs.order_by('-created_at')

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Reporte de emergencia creado exitosamente.',
            'data': self.get_serializer(obj).data
        }, status=status.HTTP_201_CREATED)


class EmergencyReportDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/emergencias/<id>/
    PUT    /api/emergencias/<id>/
    PATCH  /api/emergencias/<id>/
    DELETE /api/emergencias/<id>/
    """
    renderer_classes = [BrowsableAPIRenderer, JSONRenderer]
    queryset = EmergencyReport.objects.all()
    serializer_class = EmergencyReportCRUDSerializer

    def get_serializer(self, *args, **kwargs):
        if self.request.method == 'PATCH':
            kwargs.setdefault('partial', True)
        return super().get_serializer(*args, **kwargs)

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response({
            'message': 'Reporte actualizado exitosamente.',
            'data': self.get_serializer(obj).data
        })

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.delete()
        return Response({'message': 'Reporte eliminado correctamente.'},
                        status=status.HTTP_200_OK)
