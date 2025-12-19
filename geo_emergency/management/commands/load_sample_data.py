from django.core.management.base import BaseCommand
from django.utils import timezone
from geo_emergency.models import Shelter, RiskZone, SystemAlert
import json


class Command(BaseCommand):
    help = 'Carga datos de ejemplo para HydroAssist'

    def handle(self, *args, **options):
        self.stdout.write('Cargando datos de ejemplo...')
        
        # Crear refugios de ejemplo (área de Buenos Aires)
        shelters_data = [
            {
                'name': 'Centro Comunal San Telmo',
                'address': 'Defensa 755, San Telmo, CABA',
                'latitude': -34.6217,
                'longitude': -58.3725,
                'capacity': 150,
                'current_occupancy': 35,
                'contact_phone': '+54-11-4300-4000'
            },
            {
                'name': 'Polideportivo La Boca',
                'address': 'Av. Almirante Brown 269, La Boca, CABA',
                'latitude': -34.6345,
                'longitude': -58.3644,
                'capacity': 200,
                'current_occupancy': 80,
                'contact_phone': '+54-11-4300-4001'
            },
            {
                'name': 'Escuela Nº 15 Puerto Madero',
                'address': 'Juana Manso 895, Puerto Madero, CABA',
                'latitude': -34.6092,
                'longitude': -58.3617,
                'capacity': 100,
                'current_occupancy': 15,
                'contact_phone': '+54-11-4300-4002'
            },
            {
                'name': 'Club Atlético Barracas',
                'address': 'Av. Montes de Oca 1240, Barracas, CABA',
                'latitude': -34.6264,
                'longitude': -58.3803,
                'capacity': 180,
                'current_occupancy': 60,
                'contact_phone': '+54-11-4300-4003'
            }
        ]
        
        for shelter_data in shelters_data:
            shelter, created = Shelter.objects.get_or_create(
                name=shelter_data['name'],
                defaults=shelter_data
            )
            if created:
                self.stdout.write(f'✓ Creado refugio: {shelter.name}')
        
        # Crear zonas de riesgo de ejemplo
        risk_zones_data = [
            {
                'name': 'Zona Ribereña Sur',
                'risk_level': 'high',
                'description': 'Área propensa a inundaciones por crecidas del Río de la Plata',
                'area_geojson': json.dumps({
                    "type": "Polygon",
                    "coordinates": [[
                        [-58.3700, -34.6050],
                        [-58.3600, -34.6050],
                        [-58.3600, -34.6150],
                        [-58.3700, -34.6150],
                        [-58.3700, -34.6050]
                    ]]
                })
            },
            {
                'name': 'Cuenca Barracas-La Boca',
                'risk_level': 'medium',
                'description': 'Zona con riesgo moderado de anegamiento por lluvias intensas',
                'area_geojson': json.dumps({
                    "type": "Polygon",
                    "coordinates": [[
                        [-58.3850, -34.6200],
                        [-58.3650, -34.6200],
                        [-58.3650, -34.6400],
                        [-58.3850, -34.6400],
                        [-58.3850, -34.6200]
                    ]]
                })
            }
        ]
        
        for zone_data in risk_zones_data:
            zone, created = RiskZone.objects.get_or_create(
                name=zone_data['name'],
                defaults=zone_data
            )
            if created:
                self.stdout.write(f'✓ Creada zona de riesgo: {zone.name}')
        
        # Crear alertas del sistema de ejemplo
        alerts_data = [
            {
                'title': 'Alerta Meteorológica',
                'message': 'Se esperan lluvias intensas en las próximas 6 horas. Nivel amarillo.',
                'alert_type': 'weather',
                'priority': 'warning',
                'affected_area_geojson': json.dumps({
                    "type": "Polygon",
                    "coordinates": [[
                        [-58.4000, -34.6000],
                        [-58.3500, -34.6000],
                        [-58.3500, -34.6500],
                        [-58.4000, -34.6500],
                        [-58.4000, -34.6000]
                    ]]
                })
            },
            {
                'title': 'Sistema Operativo',
                'message': 'Todos los sistemas funcionando correctamente.',
                'alert_type': 'system',
                'priority': 'info'
            }
        ]
        
        for alert_data in alerts_data:
            alert, created = SystemAlert.objects.get_or_create(
                title=alert_data['title'],
                defaults=alert_data
            )
            if created:
                self.stdout.write(f'✓ Creada alerta: {alert.title}')
        
        self.stdout.write(
            self.style.SUCCESS('✓ Datos de ejemplo cargados correctamente!')
        )