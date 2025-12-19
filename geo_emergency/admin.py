from django.contrib import admin
from .models import Shelter, RiskZone, EmergencyReport, SystemAlert


@admin.register(Shelter)
class ShelterAdmin(admin.ModelAdmin):
    list_display = ('name', 'address', 'capacity', 'current_occupancy', 'is_available', 'is_active')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'address')
    readonly_fields = ('created_at', 'updated_at', 'is_available', 'availability_percentage')
    
    fieldsets = (
        ('Información Básica', {
            'fields': ('name', 'address', 'latitude', 'longitude')
        }),
        ('Capacidad', {
            'fields': ('capacity', 'current_occupancy', 'is_available', 'availability_percentage')
        }),
        ('Contacto', {
            'fields': ('contact_phone',)
        }),
        ('Estado', {
            'fields': ('is_active',)
        }),
        ('Fechas', {
            'fields': ('created_at', 'updated_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(RiskZone)
class RiskZoneAdmin(admin.ModelAdmin):
    list_display = ('name', 'risk_level', 'is_active', 'last_event_date')
    list_filter = ('risk_level', 'is_active', 'created_at')
    search_fields = ('name', 'description')
    readonly_fields = ('created_at', 'updated_at', 'area_coordinates')


@admin.register(EmergencyReport)
class EmergencyReportAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'severity', 'status', 'address', 'reporter_name', 'created_at')
    list_filter = ('event_type', 'severity', 'status', 'created_at')
    search_fields = ('description', 'address', 'reporter_name', 'reporter_email')
    readonly_fields = ('created_at', 'updated_at', 'location_geojson')
    
    fieldsets = (
        ('Información del Evento', {
            'fields': ('event_type', 'severity', 'status', 'description')
        }),
        ('Ubicación', {
            'fields': ('latitude', 'longitude', 'address', 'location_geojson')
        }),
        ('Información del Reportero', {
            'fields': ('reporter_name', 'reporter_phone', 'reporter_email')
        }),
        ('Fechas', {
            'fields': ('created_at', 'updated_at', 'resolved_at'),
            'classes': ('collapse',)
        }),
    )


@admin.register(SystemAlert)
class SystemAlertAdmin(admin.ModelAdmin):
    list_display = ('title', 'alert_type', 'priority', 'is_active', 'is_current', 'created_at')
    list_filter = ('alert_type', 'priority', 'is_active', 'created_at')
    search_fields = ('title', 'message')
    readonly_fields = ('created_at', 'is_current')
    
    readonly_fields = ('created_at', 'is_current', 'affected_area_coordinates')
    
    fieldsets = (
        ('Información de la Alerta', {
            'fields': ('title', 'message', 'alert_type', 'priority')
        }),
        ('Área Afectada', {
            'fields': ('affected_area_geojson', 'affected_area_coordinates')
        }),
        ('Programación', {
            'fields': ('is_active', 'start_time', 'end_time')
        }),
        ('Estado', {
            'fields': ('is_current', 'created_at'),
            'classes': ('collapse',)
        }),
    )
