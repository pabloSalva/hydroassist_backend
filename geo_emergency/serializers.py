from rest_framework import serializers
import json
import math
from .models import Shelter, RiskZone, EmergencyReport, SystemAlert


class ShelterSerializer(serializers.ModelSerializer):
    """Serializer para refugios en formato GeoJSON"""
    is_available = serializers.ReadOnlyField()
    availability_percentage = serializers.ReadOnlyField()
    location_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = Shelter
        fields = '__all__'


class ShelterListSerializer(serializers.ModelSerializer):
    """Serializer básico para lista de refugios"""
    is_available = serializers.ReadOnlyField()
    availability_percentage = serializers.ReadOnlyField()
    distance = serializers.FloatField(read_only=True)  # Para búsquedas por proximidad
    location_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = Shelter
        fields = [
            'id', 'name', 'address', 'latitude', 'longitude', 'capacity', 'current_occupancy',
            'contact_phone', 'is_active', 'is_available', 
            'availability_percentage', 'distance', 'location_geojson'
        ]


class RiskZoneSerializer(serializers.ModelSerializer):
    """Serializer para zonas de riesgo"""
    area_coordinates = serializers.ReadOnlyField()
    
    class Meta:
        model = RiskZone
        fields = '__all__'


class EmergencyReportSerializer(serializers.ModelSerializer):
    """Serializer para reportes de emergencia"""
    location_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = EmergencyReport
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at', 'resolved_at')


class EmergencyReportGeoSerializer(serializers.ModelSerializer):
    """Serializer para reportes de emergencia con datos geoespaciales"""
    location_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = EmergencyReport
        fields = '__all__'


class SystemAlertSerializer(serializers.ModelSerializer):
    """Serializer para alertas del sistema"""
    is_current = serializers.ReadOnlyField()
    affected_area_coordinates = serializers.ReadOnlyField()
    
    class Meta:
        model = SystemAlert
        fields = '__all__'
        read_only_fields = ('created_at',)


class SystemAlertGeoSerializer(serializers.ModelSerializer):
    """Serializer para alertas del sistema con datos geoespaciales"""
    is_current = serializers.ReadOnlyField()
    affected_area_coordinates = serializers.ReadOnlyField()
    
    class Meta:
        model = SystemAlert
        fields = '__all__'


# Serializers específicos para respuestas del chatbot
class ChatbotLocationResponse(serializers.Serializer):
    """Serializer para respuestas de ubicación del chatbot"""
    type = serializers.CharField()  # 'shelter', 'risk_zone', 'emergency'
    message = serializers.CharField()
    data = serializers.JSONField()
    geojson = serializers.JSONField(required=False)


class NearbySearchSerializer(serializers.Serializer):
    """Serializer para validar búsquedas por proximidad"""
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    radius = serializers.FloatField(min_value=0.1, max_value=50, default=5.0)  # km
    type = serializers.ChoiceField(
        choices=['shelter', 'risk_zone', 'emergency', 'all'],
        default='shelter'
    )


class RiskAssessmentSerializer(serializers.Serializer):
    """Serializer para evaluación de riesgo"""
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    
    def validate(self, data):
        """Validar que las coordenadas estén dentro del área de cobertura"""
        # Aquí puedes agregar validaciones específicas para tu área de cobertura
        return data


# Serializers para el sistema de chat
class ChatMessageSerializer(serializers.Serializer):
    """Serializer para validar mensajes de chat del frontend"""
    message = serializers.CharField(max_length=1000, required=True)
    user_location = serializers.DictField(required=False)
    
    def validate_user_location(self, value):
        """Validar formato de ubicación del usuario"""
        if value:
            if 'lat' not in value or 'lng' not in value:
                raise serializers.ValidationError(
                    "user_location debe contener 'lat' y 'lng'"
                )
            try:
                lat = float(value['lat'])
                lng = float(value['lng'])
                if not (-90 <= lat <= 90):
                    raise serializers.ValidationError("Latitud fuera de rango")
                if not (-180 <= lng <= 180):
                    raise serializers.ValidationError("Longitud fuera de rango")
            except (ValueError, TypeError):
                raise serializers.ValidationError(
                    "lat y lng deben ser números válidos"
                )
        return value


class ChatResponseSerializer(serializers.Serializer):
    """Serializer para respuestas del chatbot a enviar al frontend"""
    message = serializers.CharField()
    response = serializers.CharField(required=False)  # Para compatibilidad
    type = serializers.CharField(required=False)
    geojson = serializers.ListField(required=False)
    center = serializers.DictField(required=False)
    search_type = serializers.CharField(required=False)
    location = serializers.DictField(required=False)