from rest_framework import serializers
import json
import math
from .models import Shelter, RiskZone, EmergencyReport, SystemAlert, Watershed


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
    """Serializer para zonas de riesgo con geometría PostGIS"""
    area_coordinates = serializers.ReadOnlyField()
    area_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = RiskZone
        fields = '__all__'


class WatershedSerializer(serializers.ModelSerializer):
    """Serializer para cuencas hidrográficas con geometría PostGIS"""
    area_coordinates = serializers.ReadOnlyField()
    area_geojson = serializers.ReadOnlyField()
    
    class Meta:
        model = Watershed
        fields = '__all__'


class WatershedCRUDSerializer(serializers.ModelSerializer):
    """
    Serializer para operaciones CRUD de cuencas hidrográficas.
    Acepta la geometría en dos formatos de entrada:
      - coordinates: [[lng, lat], ...]  (lista plana del anillo exterior)
      - geometry: {"type": "Polygon", "coordinates": [[...]]}  (GeoJSON)
    Devuelve la geometría a través de area_geojson y area_coordinates.
    """
    area_geojson = serializers.ReadOnlyField()
    area_coordinates = serializers.ReadOnlyField()

    coordinates = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        write_only=True,
        required=False,
        help_text="Anillo exterior del polígono como lista de [lng, lat]",
    )
    geometry = serializers.DictField(
        write_only=True,
        required=False,
        help_text='Geometría GeoJSON: {"type": "Polygon", "coordinates": [[...]]}',
    )

    class Meta:
        model = Watershed
        fields = [
            'id', 'nombre',
            'pendiente_media', 'superficie_km2',
            'municipios', 'tipo', 'observaciones',
            'is_active', 'created_at', 'updated_at',
            'area_geojson', 'area_coordinates',
            # write-only
            'coordinates', 'geometry',
        ]
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, data):
        coordinates = data.get('coordinates')
        geometry = data.get('geometry')
        # Requerir geometría sólo en creación
        if self.instance is None and not coordinates and not geometry:
            raise serializers.ValidationError(
                "Se requieren coordenadas. Usa 'coordinates' [[lng,lat],...] "
                "o 'geometry' en formato GeoJSON Polygon."
            )
        return data

    def _build_polygon(self, coordinates=None, geometry=None):
        from django.contrib.gis.geos import Polygon as GEOSPolygon

        if geometry:
            if geometry.get('type') != 'Polygon':
                raise serializers.ValidationError(
                    {'geometry': "El tipo de geometría debe ser 'Polygon'."}
                )
            ring = geometry['coordinates'][0]
        elif coordinates:
            ring = coordinates
        else:
            return None

        coords = [tuple(c) for c in ring]
        # Cerrar el polígono si es necesario
        if coords[0] != coords[-1]:
            coords.append(coords[0])

        try:
            return GEOSPolygon(coords, srid=4326)
        except Exception as exc:
            raise serializers.ValidationError({'coordinates': f'Geometría inválida: {exc}'})

    def create(self, validated_data):
        coordinates = validated_data.pop('coordinates', None)
        geometry = validated_data.pop('geometry', None)
        polygon = self._build_polygon(coordinates, geometry)
        if polygon is None:
            raise serializers.ValidationError("Se requieren coordenadas válidas.")
        validated_data['area'] = polygon
        return super().create(validated_data)

    def update(self, instance, validated_data):
        coordinates = validated_data.pop('coordinates', None)
        geometry = validated_data.pop('geometry', None)
        if coordinates or geometry:
            polygon = self._build_polygon(coordinates, geometry)
            if polygon:
                validated_data['area'] = polygon
        return super().update(instance, validated_data)


class ShelterCRUDSerializer(serializers.ModelSerializer):
    """
    Serializer CRUD para refugios.
    La ubicación se puede enviar como:
      - lat / lng  (write-only, formato numérico)
      - location_geojson devuelve el punto en salida
    """
    location_geojson = serializers.ReadOnlyField()
    is_available = serializers.ReadOnlyField()
    availability_percentage = serializers.ReadOnlyField()

    lat = serializers.FloatField(write_only=True, required=False,
                                  min_value=-90, max_value=90,
                                  help_text="Latitud del refugio")
    lng = serializers.FloatField(write_only=True, required=False,
                                  min_value=-180, max_value=180,
                                  help_text="Longitud del refugio")

    class Meta:
        model = Shelter
        fields = [
            'id', 'name', 'address', 'capacity', 'current_occupancy',
            'contact_phone', 'is_active', 'created_at', 'updated_at',
            'location_geojson', 'is_available', 'availability_percentage',
            # write-only
            'lat', 'lng',
        ]
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, data):
        if self.instance is None and 'lat' not in data and 'lng' not in data:
            raise serializers.ValidationError(
                "Se requieren 'lat' y 'lng' para crear un refugio."
            )
        return data

    def _build_point(self, lat, lng):
        from django.contrib.gis.geos import Point as GEOSPoint
        return GEOSPoint(lng, lat, srid=4326)

    def create(self, validated_data):
        lat = validated_data.pop('lat', None)
        lng = validated_data.pop('lng', None)
        if lat is None or lng is None:
            raise serializers.ValidationError("Se requieren 'lat' y 'lng'.")
        validated_data['location'] = self._build_point(lat, lng)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        lat = validated_data.pop('lat', None)
        lng = validated_data.pop('lng', None)
        if lat is not None and lng is not None:
            validated_data['location'] = self._build_point(lat, lng)
        return super().update(instance, validated_data)


class RiskZoneCRUDSerializer(serializers.ModelSerializer):
    """
    Serializer CRUD para zonas de riesgo.
    La geometría se puede enviar como:
      - coordinates: [[lng, lat], ...]
      - geometry: {"type": "Polygon", "coordinates": [[...]]}  (GeoJSON)
    """
    area_geojson = serializers.ReadOnlyField()
    area_coordinates = serializers.ReadOnlyField()

    coordinates = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField()),
        write_only=True, required=False,
        help_text="Anillo exterior del polígono como lista de [lng, lat]",
    )
    geometry = serializers.DictField(
        write_only=True, required=False,
        help_text='GeoJSON Polygon: {"type": "Polygon", "coordinates": [[...]]}',
    )

    class Meta:
        model = RiskZone
        fields = [
            'id', 'name', 'risk_level', 'description', 'cuenca',
            'poblacion_aprox', 'last_event_date', 'is_active',
            'created_at', 'updated_at',
            'area_geojson', 'area_coordinates',
            # write-only
            'coordinates', 'geometry',
        ]
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, data):
        if self.instance is None and not data.get('coordinates') and not data.get('geometry'):
            raise serializers.ValidationError(
                "Se requiere geometría. Usa 'coordinates' [[lng,lat],...] "
                "o 'geometry' en formato GeoJSON Polygon."
            )
        return data

    def _build_polygon(self, coordinates=None, geometry=None):
        from django.contrib.gis.geos import Polygon as GEOSPolygon
        if geometry:
            if geometry.get('type') != 'Polygon':
                raise serializers.ValidationError(
                    {'geometry': "El tipo de geometría debe ser 'Polygon'."}
                )
            ring = geometry['coordinates'][0]
        elif coordinates:
            ring = coordinates
        else:
            return None
        coords = [tuple(c) for c in ring]
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        try:
            return GEOSPolygon(coords, srid=4326)
        except Exception as exc:
            raise serializers.ValidationError({'coordinates': f'Geometría inválida: {exc}'})

    def create(self, validated_data):
        coordinates = validated_data.pop('coordinates', None)
        geometry = validated_data.pop('geometry', None)
        polygon = self._build_polygon(coordinates, geometry)
        if polygon is None:
            raise serializers.ValidationError("Se requieren coordenadas válidas.")
        validated_data['area'] = polygon
        return super().create(validated_data)

    def update(self, instance, validated_data):
        coordinates = validated_data.pop('coordinates', None)
        geometry = validated_data.pop('geometry', None)
        if coordinates or geometry:
            polygon = self._build_polygon(coordinates, geometry)
            if polygon:
                validated_data['area'] = polygon
        return super().update(instance, validated_data)


class EmergencyReportCRUDSerializer(serializers.ModelSerializer):
    """
    Serializer CRUD para reportes de emergencia.
    La ubicación se envía con 'lat' / 'lng' (write-only).
    """
    location_geojson = serializers.ReadOnlyField()

    lat = serializers.FloatField(write_only=True, required=False,
                                  min_value=-90, max_value=90,
                                  help_text="Latitud del evento")
    lng = serializers.FloatField(write_only=True, required=False,
                                  min_value=-180, max_value=180,
                                  help_text="Longitud del evento")

    class Meta:
        model = EmergencyReport
        fields = [
            'id', 'event_type', 'severity', 'status', 'address',
            'description', 'reporter_name', 'reporter_phone', 'reporter_email',
            'created_at', 'updated_at', 'resolved_at',
            'location_geojson',
            # write-only
            'lat', 'lng',
        ]
        read_only_fields = ('id', 'created_at', 'updated_at', 'resolved_at')

    def validate(self, data):
        if self.instance is None and 'lat' not in data and 'lng' not in data:
            raise serializers.ValidationError(
                "Se requieren 'lat' y 'lng' para crear un reporte."
            )
        return data

    def _build_point(self, lat, lng):
        from django.contrib.gis.geos import Point as GEOSPoint
        return GEOSPoint(lng, lat, srid=4326)

    def create(self, validated_data):
        lat = validated_data.pop('lat', None)
        lng = validated_data.pop('lng', None)
        if lat is None or lng is None:
            raise serializers.ValidationError("Se requieren 'lat' y 'lng'.")
        validated_data['location'] = self._build_point(lat, lng)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        lat = validated_data.pop('lat', None)
        lng = validated_data.pop('lng', None)
        if lat is not None and lng is not None:
            validated_data['location'] = self._build_point(lat, lng)
        return super().update(instance, validated_data)


class EmergencyReportSerializer(serializers.ModelSerializer):
    """Serializer para reportes de emergencia"""
    location_geojson = serializers.ReadOnlyField()
    # Aceptar latitude/longitude separados (desde el chatbot) como alternativa al campo location
    latitude = serializers.FloatField(write_only=True, required=False)
    longitude = serializers.FloatField(write_only=True, required=False)
    
    class Meta:
        model = EmergencyReport
        fields = '__all__'
        read_only_fields = ('created_at', 'updated_at', 'resolved_at')
        extra_kwargs = {
            'location': {'required': False},
        }
    
    def create(self, validated_data):
        """Crear el reporte construyendo el PointField desde lat/lon si es necesario"""
        from django.contrib.gis.geos import Point
        lat = validated_data.pop('latitude', None)
        lon = validated_data.pop('longitude', None)
        
        if 'location' not in validated_data or validated_data['location'] is None:
            if lat is not None and lon is not None:
                validated_data['location'] = Point(lon, lat, srid=4326)
            else:
                # Default a Plaza Moreno si no hay coordenadas
                validated_data['location'] = Point(-57.9536, -34.9205, srid=4326)
        
        return super().create(validated_data)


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