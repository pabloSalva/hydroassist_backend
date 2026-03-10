from django.contrib.gis.db import models as gis_models
from django.contrib.gis.geos import Point, Polygon, MultiPolygon
from django.db import models
from django.utils import timezone
import json


class Shelter(models.Model):
    """Modelo para refugios de emergencia"""
    name = models.CharField(max_length=200)
    address = models.TextField()
    # Usando PostGIS PointField para ubicación geoespacial
    location = gis_models.PointField(srid=4326, help_text="Ubicación del refugio (POINT)")
    capacity = models.IntegerField()
    current_occupancy = models.IntegerField(default=0)
    contact_phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Refugio"
        verbose_name_plural = "Refugios"
    
    def __str__(self):
        return self.name
    
    @property
    def is_available(self):
        return self.current_occupancy < self.capacity
    
    @property
    def availability_percentage(self):
        return ((self.capacity - self.current_occupancy) / self.capacity) * 100
    
    @property
    def latitude(self):
        """Retrocompatibilidad: devuelve latitud"""
        return self.location.y if self.location else None
    
    @property
    def longitude(self):
        """Retrocompatibilidad: devuelve longitud"""
        return self.location.x if self.location else None
    
    @property
    def location_geojson(self):
        """Devuelve la ubicación en formato GeoJSON"""
        if self.location:
            return {
                "type": "Point",
                "coordinates": [self.location.x, self.location.y]
            }
        return None


class RiskZone(models.Model):
    """Modelo para zonas de riesgo hídrico"""
    RISK_LEVELS = [
        ('low', 'Bajo'),
        ('medium', 'Medio'),
        ('high', 'Alto'),
        ('critical', 'Crítico'),
    ]
    
    name = models.CharField(max_length=200)
    risk_level = models.CharField(max_length=10, choices=RISK_LEVELS)
    # Usando PostGIS PolygonField para área geoespacial
    area = gis_models.PolygonField(srid=4326, help_text="Área de riesgo (POLYGON)")
    description = models.TextField(blank=True)
    # Campos adicionales del GeoJSON
    cuenca = models.CharField(max_length=100, blank=True, help_text="Cuenca hidrográfica")
    poblacion_aprox = models.IntegerField(null=True, blank=True, help_text="Población aproximada afectada")
    last_event_date = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Zona de Riesgo"
        verbose_name_plural = "Zonas de Riesgo"
    
    def __str__(self):
        return f"{self.name} - {self.get_risk_level_display()}"
    
    @property
    def area_geojson(self):
        """Devuelve el área en formato GeoJSON"""
        if self.area:
            return {
                "type": "Polygon",
                "coordinates": list(self.area.coords)
            }
        return None
    
    @property
    def area_coordinates(self):
        """Devuelve las coordenadas del área como lista de Python"""
        if self.area:
            return list(self.area.coords)
        return None


class EmergencyReport(models.Model):
    """Modelo para reportes de emergencia"""
    EVENT_TYPES = [
        ('flood', 'Inundación'),
        ('drought', 'Sequía'),
        ('contamination', 'Contaminación'),
        ('infrastructure', 'Falla de Infraestructura'),
        ('other', 'Otro'),
    ]
    
    SEVERITY_LEVELS = [
        ('low', 'Baja'),
        ('medium', 'Media'),
        ('high', 'Alta'),
        ('critical', 'Crítica'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pendiente'),
        ('in_progress', 'En Proceso'),
        ('resolved', 'Resuelto'),
        ('closed', 'Cerrado'),
    ]
    
    event_type = models.CharField(max_length=20, choices=EVENT_TYPES)
    severity = models.CharField(max_length=10, choices=SEVERITY_LEVELS)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    # Usando PostGIS PointField para ubicación
    location = gis_models.PointField(srid=4326, help_text="Ubicación del reporte (POINT)")
    address = models.CharField(max_length=300, blank=True)
    description = models.TextField()
    reporter_name = models.CharField(max_length=100, blank=True)
    reporter_phone = models.CharField(max_length=20, blank=True)
    reporter_email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        verbose_name = "Reporte de Emergencia"
        verbose_name_plural = "Reportes de Emergencia"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.get_event_type_display()} - {self.get_severity_display()} ({self.created_at.strftime('%d/%m/%Y')})"
    
    @property
    def latitude(self):
        """Retrocompatibilidad: devuelve latitud"""
        return self.location.y if self.location else None
    
    @property
    def longitude(self):
        """Retrocompatibilidad: devuelve longitud"""
        return self.location.x if self.location else None
    
    @property
    def location_geojson(self):
        """Devuelve la ubicación en formato GeoJSON"""
        if self.location:
            return {
                "type": "Point",
                "coordinates": [self.location.x, self.location.y]
            }
        return None


class SystemAlert(models.Model):
    """Modelo para alertas del sistema"""
    ALERT_TYPES = [
        ('weather', 'Meteorológica'),
        ('water_level', 'Nivel de Agua'),
        ('system', 'Sistema'),
        ('maintenance', 'Mantenimiento'),
    ]
    
    PRIORITY_LEVELS = [
        ('info', 'Información'),
        ('warning', 'Advertencia'),
        ('alert', 'Alerta'),
        ('emergency', 'Emergencia'),
    ]
    
    title = models.CharField(max_length=200)
    message = models.TextField()
    alert_type = models.CharField(max_length=20, choices=ALERT_TYPES)
    priority = models.CharField(max_length=10, choices=PRIORITY_LEVELS)
    # Usando PostGIS PolygonField para área afectada (opcional)
    affected_area = gis_models.PolygonField(srid=4326, null=True, blank=True, help_text="Área afectada (POLYGON)")
    is_active = models.BooleanField(default=True)
    start_time = models.DateTimeField(default=timezone.now)
    end_time = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = "Alerta del Sistema"
        verbose_name_plural = "Alertas del Sistema"
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.title} - {self.get_priority_display()}"
    
    @property
    def is_current(self):
        now = timezone.now()
        if self.end_time:
            return self.start_time <= now <= self.end_time and self.is_active
        return self.start_time <= now and self.is_active
    
    @property
    def affected_area_geojson(self):
        """Devuelve el área afectada en formato GeoJSON"""
        if self.affected_area:
            return {
                "type": "Polygon",
                "coordinates": list(self.affected_area.coords)
            }
        return None
    
    @property
    def affected_area_coordinates(self):
        """Devuelve las coordenadas del área afectada como lista de Python"""
        if self.affected_area:
            return list(self.affected_area.coords)
        return None


class Watershed(models.Model):
    """Modelo para cuencas hidrográficas"""
    nombre = models.CharField(max_length=200, unique=True)
    area = gis_models.PolygonField(srid=4326, help_text="Área de la cuenca (POLYGON)")
    # Atributos técnicos
    pendiente_media = models.FloatField(null=True, blank=True, help_text="Pendiente media en %")
    superficie_km2 = models.FloatField(null=True, blank=True, help_text="Superficie en km²")
    municipios = models.JSONField(default=list, blank=True, help_text="Lista de municipios")
    tipo = models.CharField(max_length=100, blank=True, help_text="Tipo de cuenca (urbana/rural/mixta)")
    observaciones = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        verbose_name = "Cuenca Hidrográfica"
        verbose_name_plural = "Cuencas Hidrográficas"
        ordering = ['nombre']
    
    def __str__(self):
        return self.nombre
    
    @property
    def area_geojson(self):
        """Devuelve el área en formato GeoJSON"""
        if self.area:
            return {
                "type": "Polygon",
                "coordinates": list(self.area.coords)
            }
        return None
    
    @property
    def area_coordinates(self):
        """Devuelve las coordenadas del área como lista de Python"""
        if self.area:
            return list(self.area.coords)
        return None
