from rest_framework import generics, status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from django.utils import timezone
from django.db.models import Q, F
from django.conf import settings
import math
import json

from .models import Shelter, RiskZone, EmergencyReport, SystemAlert
from .serializers import (
    ShelterSerializer, ShelterListSerializer, RiskZoneSerializer,
    EmergencyReportSerializer, EmergencyReportGeoSerializer,
    SystemAlertSerializer, SystemAlertGeoSerializer,
    ChatbotLocationResponse, NearbySearchSerializer, RiskAssessmentSerializer,
    ChatMessageSerializer, ChatResponseSerializer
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


@api_view(['GET'])
def nearby_locations(request):
    """
    Endpoint para buscar ubicaciones cercanas
    /api/geo/nearby/?lat=-34.6118&lon=-58.3960&type=shelter&radius=5
    """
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
        # Buscar refugios cercanos
        shelters = Shelter.objects.filter(is_active=True)
        
        # Calcular distancias y filtrar
        nearby_shelters = []
        for shelter in shelters:
            distance = calculate_distance(search_lat, search_lon, shelter.latitude, shelter.longitude)
            if distance <= radius_km:
                # Agregar campo distance temporalmente
                shelter.distance = distance
                nearby_shelters.append(shelter)
        
        # Ordenar por distancia
        nearby_shelters.sort(key=lambda x: x.distance)
        nearby_shelters = nearby_shelters[:10]
        
        shelter_data = ShelterListSerializer(nearby_shelters, many=True).data
        response_data['results'].append({
            'type': 'shelters',
            'count': len(shelter_data),
            'data': shelter_data
        })
    
    if location_type in ['risk_zone', 'all']:
        # Buscar zonas de riesgo que contengan el punto
        risk_zones = []
        for zone in RiskZone.objects.filter(is_active=True):
            if zone.area_coordinates:
                try:
                    geojson = json.loads(zone.area_geojson) if isinstance(zone.area_geojson, str) else zone.area_geojson
                    if geojson.get('type') == 'Polygon' and geojson.get('coordinates'):
                        # Usar el primer anillo del polígono
                        coords = geojson['coordinates'][0]
                        if point_in_polygon(search_lat, search_lon, coords):
                            risk_zones.append(zone)
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue
        
        risk_data = RiskZoneSerializer(risk_zones, many=True).data
        response_data['results'].append({
            'type': 'risk_zones',
            'count': len(risk_data),
            'data': risk_data
        })
    
    if location_type in ['emergency', 'all']:
        # Buscar reportes de emergencia recientes cercanos
        recent_reports_queryset = EmergencyReport.objects.filter(
            created_at__gte=timezone.now() - timezone.timedelta(days=7)
        )
        
        nearby_reports = []
        for report in recent_reports_queryset:
            distance = calculate_distance(search_lat, search_lon, report.latitude, report.longitude)
            if distance <= radius_km:
                report.distance = distance
                nearby_reports.append(report)
        
        nearby_reports.sort(key=lambda x: x.distance)
        nearby_reports = nearby_reports[:10]
        
        report_data = EmergencyReportGeoSerializer(nearby_reports, many=True).data
        response_data['results'].append({
            'type': 'emergency_reports',
            'count': len(report_data),
            'data': report_data
        })
    
    return Response(response_data)


@api_view(['GET'])
def risk_assessment(request):
    """
    Endpoint para evaluar riesgo en una ubicación
    /api/geo/risk/?lat=-34.6118&lon=-58.3960
    """
    serializer = RiskAssessmentSerializer(data=request.GET)
    if not serializer.is_valid():
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    data = serializer.validated_data
    search_lat = data['lat']
    search_lon = data['lon']
    
    # Buscar zonas de riesgo que contengan el punto
    risk_zones = []
    for zone in RiskZone.objects.filter(is_active=True):
        if zone.area_coordinates:
            try:
                geojson = json.loads(zone.area_geojson) if isinstance(zone.area_geojson, str) else zone.area_geojson
                if geojson.get('type') == 'Polygon' and geojson.get('coordinates'):
                    coords = geojson['coordinates'][0]
                    if point_in_polygon(search_lat, search_lon, coords):
                        risk_zones.append(zone)
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
    
    # Buscar reportes de emergencia recientes en el área (2km)
    recent_reports_count = 0
    for report in EmergencyReport.objects.filter(
        created_at__gte=timezone.now() - timezone.timedelta(days=30),
        status__in=['pending', 'in_progress']
    ):
        distance = calculate_distance(search_lat, search_lon, report.latitude, report.longitude)
        if distance <= 2.0:  # 2km
            recent_reports_count += 1
    
    # Determinar nivel de riesgo general
    risk_level = 'low'
    risk_description = 'Zona de bajo riesgo'
    
    if risk_zones:
        # Ordenar por nivel de riesgo (crítico > alto > medio > bajo)
        risk_order = {'critical': 4, 'high': 3, 'medium': 2, 'low': 1}
        risk_zones.sort(key=lambda x: risk_order.get(x.risk_level, 0), reverse=True)
        
        highest_risk = risk_zones[0]
        risk_level = highest_risk.risk_level
        risk_description = f"Zona de riesgo {highest_risk.get_risk_level_display().lower()}: {highest_risk.description}"
    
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
    
    Este endpoint:
    1. Recibe mensajes del frontend React
    2. Valida los datos de entrada
    3. Genera un sender_id único por sesión
    4. Envía el mensaje a Rasa Server (/webhooks/rest/webhook)
    5. Procesa la respuesta de Rasa
    6. Devuelve respuesta estructurada al frontend
    
    Flujo: Frontend → Django → Rasa → Action Server → Django API → Rasa → Django → Frontend
    """
    from django.conf import settings
    import requests
    from .serializers import ChatMessageSerializer, ChatResponseSerializer
    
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
    
    # Generar sender_id único para la sesión (Rasa lo usa para tracking)
    sender_id = request.session.get('chat_session_id')
    if not sender_id:
        import uuid
        sender_id = str(uuid.uuid4())
        request.session['chat_session_id'] = sender_id
    
    try:
        # Preparar mensaje para Rasa
        # Formato requerido por Rasa: {"sender": "user_id", "message": "texto"}
        rasa_request = {
            "sender": sender_id,
            "message": message
        }
        
        # Comunicarse con Rasa Server
        rasa_url = getattr(settings, 'RASA_SERVER_URL', 'http://localhost:5005')
        chatbot_response = requests.post(
            f"{rasa_url}/webhooks/rest/webhook",
            json=rasa_request,
            timeout=30,  # Timeout más largo para permitir procesamiento de acciones
            headers={'Content-Type': 'application/json'}
        )
        
        if chatbot_response.status_code != 200:
            raise requests.RequestException(f"Rasa error: {chatbot_response.status_code}")
        
        # Rasa devuelve una lista de respuestas del bot
        chatbot_data = chatbot_response.json()
        
        if not chatbot_data or len(chatbot_data) == 0:
            return Response({
                'message': 'Lo siento, no entendí tu mensaje. ¿Podrías reformularlo?',
                'response': 'No se recibió respuesta del asistente.',
            }, status=status.HTTP_200_OK)
        
        # Combinar múltiples respuestas de Rasa en una sola
        bot_messages = []
        for msg in chatbot_data:
            if 'text' in msg:
                bot_messages.append(msg['text'])
        
        combined_message = '\n\n'.join(bot_messages) if bot_messages else 'Lo siento, no pude generar una respuesta.'
        
        # Procesar respuesta del chatbot
        response_data = {
            'message': combined_message,
            'response': combined_message,
        }
        
        # Agregar datos estructurados según el tipo de respuesta y ubicación del usuario
        intent = message.lower()  # Análisis simple, Rasa ya procesó la intención en el backend
        
        if user_location and ('refugio' in intent or 'shelter' in intent or 'albergue' in intent):
            # Buscar refugios cercanos para el frontend
            lat = float(user_location['lat'])
            lng = float(user_location['lng'])
            
            nearby_shelters = []
            shelters = Shelter.objects.filter(is_active=True)
            for shelter in shelters:
                distance = calculate_distance(lat, lng, shelter.latitude, shelter.longitude)
                if distance <= 10:  # 10km de radio
                    nearby_shelters.append({
                        'id': shelter.id,
                        'name': shelter.name,
                        'distance': round(distance, 2),
                        'capacity': shelter.capacity,
                        'available_capacity': shelter.available_capacity,
                        'lat': shelter.latitude,
                        'lng': shelter.longitude
                    })
            
            if nearby_shelters:
                response_data.update({
                    'type': 'shelters',
                    'geojson': [{
                        'type': 'Feature',
                        'properties': {
                            'name': shelter['name'],
                            'capacity': shelter['capacity'],
                            'available': shelter['available_capacity'] > 0
                        },
                        'geometry': {
                            'type': 'Point',
                            'coordinates': [shelter['lng'], shelter['lat']]
                        }
                    } for shelter in nearby_shelters],
                    'center': {'lat': lat, 'lng': lng}
                })
        
        elif 'emergencia' in intent or 'emergency' in intent or 'reportar' in intent:
            response_data.update({
                'type': 'emergency_reports',
                'location': user_location
            })
        
        elif user_location and ('riesgo' in intent or 'risk' in intent or 'peligro' in intent):
            # Buscar zonas de riesgo
            lat = float(user_location['lat'])
            lng = float(user_location['lng'])
            
            risk_zones = []
            zones = RiskZone.objects.filter(is_active=True)
            for zone in zones:
                if hasattr(zone, 'coordinates') and zone.coordinates:
                    risk_zones.append({
                        'id': zone.id,
                        'name': zone.name,
                        'risk_level': zone.risk_level
                    })
            
            if risk_zones:
                response_data.update({
                    'type': 'risk_zones',
                    'geojson': [{
                        'type': 'Feature',
                        'properties': {
                            'name': zone['name'],
                            'risk_level': zone['risk_level']
                        },
                        'geometry': {
                            'type': 'Point',  # Simplificado
                            'coordinates': [lng, lat]
                        }
                    } for zone in risk_zones]
                })
        
        # Validar respuesta antes de enviar
        response_serializer = ChatResponseSerializer(data=response_data)
        if response_serializer.is_valid():
            return Response(response_serializer.validated_data, status=status.HTTP_200_OK)
        else:
            # Si hay error en la serialización, enviar respuesta básica
            return Response({
                'message': response_data['message'],
                'response': response_data.get('response', response_data['message'])
            }, status=status.HTTP_200_OK)
    
    except requests.RequestException as e:
        # Error de comunicación con Rasa - respuesta fallback
        return Response({
            'message': 'Lo siento, el sistema de asistencia no está disponible en este momento. Por favor intenta más tarde o contacta a emergencias al 911 si es urgente.',
            'response': 'El asistente virtual no está disponible.',
            'error': 'rasa_unavailable'
        }, status=status.HTTP_200_OK)
    
    except Exception as e:
        # Error general
        return Response({
            'error': 'Error interno del servidor',
            'details': str(e) if settings.DEBUG else 'Error procesando mensaje'
        }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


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
    Endpoint para obtener zonas de riesgo
    """
    try:
        zones = RiskZone.objects.filter(is_active=True)
        risk_zones_geojson = []
        
        for zone in zones:
            risk_zones_geojson.append({
                'type': 'Feature',
                'properties': {
                    'name': zone.name,
                    'level': zone.risk_level,
                    'description': getattr(zone, 'description', ''),
                    'id': zone.id
                },
                'geometry': {
                    'type': 'Point',  # Ajustar según tu modelo real
                    'coordinates': [zone.longitude, zone.latitude] if hasattr(zone, 'longitude') else [0, 0]
                }
            })
        
        return Response({
            'riskZones': risk_zones_geojson,
            'count': len(risk_zones_geojson)
        }, status=status.HTTP_200_OK)
    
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
