"""
Comando para cargar datos GeoJSON en la base de datos
"""
import json
import os
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Point, Polygon
from geo_emergency.models import Shelter, RiskZone, Watershed


class Command(BaseCommand):
    help = 'Carga datos desde archivos GeoJSON a la base de datos'

    def add_arguments(self, parser):
        parser.add_argument(
            '--refugios',
            action='store_true',
            help='Cargar refugios desde refugios.geojson',
        )
        parser.add_argument(
            '--zonas-riesgo',
            action='store_true',
            help='Cargar zonas de riesgo desde zonas_riesgo.geojson',
        )
        parser.add_argument(
            '--cuencas',
            action='store_true',
            help='Cargar cuencas desde cuencas.geojson',
        )
        parser.add_argument(
            '--all',
            action='store_true',
            help='Cargar todos los datos disponibles',
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Limpiar datos existentes antes de cargar',
        )

    def handle(self, *args, **options):
        base_dir = os.path.dirname(os.path.abspath(__file__))
        
        load_all = options['all']
        clear_data = options['clear']
        
        # Determinar qué cargar
        load_refugios = options['refugios'] or load_all
        load_zonas = options['zonas_riesgo'] or load_all
        load_cuencas = options['cuencas'] or load_all
        
        if not (load_refugios or load_zonas or load_cuencas):
            self.stdout.write(self.style.WARNING(
                'No se especificó qué cargar. Usa --refugios, --zonas-riesgo, --cuencas o --all'
            ))
            return
        
        # Cargar refugios
        if load_refugios:
            self.load_refugios(base_dir, clear_data)
        
        # Cargar zonas de riesgo
        if load_zonas:
            self.load_zonas_riesgo(base_dir, clear_data)
        
        # Cargar cuencas
        if load_cuencas:
            self.load_cuencas(base_dir, clear_data)
        
        self.stdout.write(self.style.SUCCESS('\n¡Datos cargados exitosamente!'))

    def load_refugios(self, base_dir, clear_data):
        """Carga refugios desde refugios.geojson"""
        self.stdout.write('\n📍 Cargando refugios...')
        
        if clear_data:
            count = Shelter.objects.count()
            Shelter.objects.all().delete()
            self.stdout.write(self.style.WARNING(f'  - Eliminados {count} refugios existentes'))
        
        geojson_path = os.path.join(base_dir, 'refugios.geojson')
        
        if not os.path.exists(geojson_path):
            self.stdout.write(self.style.ERROR(f'  ❌ No se encontró el archivo: {geojson_path}'))
            return
        
        with open(geojson_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        created_count = 0
        updated_count = 0
        
        for feature in data['features']:
            props = feature['properties']
            coords = feature['geometry']['coordinates']
            
            # Crear Point (PostGIS usa [lng, lat])
            location = Point(coords[0], coords[1], srid=4326)
            
            # Buscar o crear refugio
            shelter, created = Shelter.objects.update_or_create(
                name=props['nombre'],
                defaults={
                    'location': location,
                    'address': props.get('direccion', ''),
                    'capacity': props.get('capacidad', 100),
                    'current_occupancy': 0,
                    'contact_phone': props.get('contacto', ''),
                    'is_active': True,
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(f'  ✓ Creado: {shelter.name}'))
            else:
                updated_count += 1
                self.stdout.write(f'  ↻ Actualizado: {shelter.name}')
        
        self.stdout.write(self.style.SUCCESS(
            f'\n  📊 Total: {created_count} creados, {updated_count} actualizados'
        ))

    def load_zonas_riesgo(self, base_dir, clear_data):
        """Carga zonas de riesgo desde zonas_riesgo.geojson"""
        self.stdout.write('\n⚠️  Cargando zonas de riesgo...')
        
        if clear_data:
            count = RiskZone.objects.count()
            RiskZone.objects.all().delete()
            self.stdout.write(self.style.WARNING(f'  - Eliminadas {count} zonas existentes'))
        
        geojson_path = os.path.join(base_dir, 'zonas_riesgo.geojson')
        
        if not os.path.exists(geojson_path):
            self.stdout.write(self.style.ERROR(f'  ❌ No se encontró el archivo: {geojson_path}'))
            return
        
        with open(geojson_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Mapeo de niveles de riesgo
        nivel_map = {
            'Bajo': 'low',
            'Medio': 'medium',
            'Alto': 'high',
            'Crítico': 'critical',
        }
        
        created_count = 0
        updated_count = 0
        
        for feature in data['features']:
            props = feature['properties']
            coords = feature['geometry']['coordinates']
            
            # Crear Polygon (PostGIS)
            # GeoJSON usa [lng, lat], que es correcto para PostGIS
            polygon = Polygon(coords[0], srid=4326)
            
            # Mapear nivel de riesgo
            nivel_texto = props.get('nivel', 'Medio')
            risk_level = nivel_map.get(nivel_texto, 'medium')
            
            # Buscar o crear zona de riesgo
            risk_zone, created = RiskZone.objects.update_or_create(
                name=props['nombre'],
                defaults={
                    'area': polygon,
                    'risk_level': risk_level,
                    'description': props.get('descripcion', ''),
                    'cuenca': props.get('cuenca', ''),
                    'poblacion_aprox': props.get('poblacion_aprox'),
                    'is_active': True,
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  ✓ Creada: {risk_zone.name} ({risk_zone.get_risk_level_display()})'
                ))
            else:
                updated_count += 1
                self.stdout.write(
                    f'  ↻ Actualizada: {risk_zone.name} ({risk_zone.get_risk_level_display()})'
                )
        
        self.stdout.write(self.style.SUCCESS(
            f'\n  📊 Total: {created_count} creadas, {updated_count} actualizadas'
        ))

    def load_cuencas(self, base_dir, clear_data):
        """Carga cuencas hidrográficas desde cuencas.geojson"""
        self.stdout.write('\n🌊 Cargando cuencas hidrográficas...')
        
        if clear_data:
            count = Watershed.objects.count()
            Watershed.objects.all().delete()
            self.stdout.write(self.style.WARNING(f'  - Eliminadas {count} cuencas existentes'))
        
        geojson_path = os.path.join(base_dir, 'cuencas.geojson')
        
        if not os.path.exists(geojson_path):
            self.stdout.write(self.style.ERROR(f'  ❌ No se encontró el archivo: {geojson_path}'))
            return
        
        with open(geojson_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        created_count = 0
        updated_count = 0
        
        for feature in data['features']:
            props = feature['properties']
            coords = feature['geometry']['coordinates']
            atributos = props.get('atributos', {})
            
            # Crear Polygon (PostGIS)
            polygon = Polygon(coords[0], srid=4326)
            
            # Buscar o crear cuenca
            watershed, created = Watershed.objects.update_or_create(
                nombre=props['nombre'],
                defaults={
                    'area': polygon,
                    'pendiente_media': atributos.get('pendiente_media'),
                    'superficie_km2': atributos.get('superficie_km2'),
                    'municipios': atributos.get('municipios', []),
                    'tipo': atributos.get('tipo', ''),
                    'observaciones': atributos.get('observaciones', ''),
                    'is_active': True,
                }
            )
            
            if created:
                created_count += 1
                self.stdout.write(self.style.SUCCESS(
                    f'  ✓ Creada: {watershed.nombre} ({watershed.superficie_km2} km²)'
                ))
            else:
                updated_count += 1
                self.stdout.write(
                    f'  ↻ Actualizada: {watershed.nombre} ({watershed.superficie_km2} km²)'
                )
        
        self.stdout.write(self.style.SUCCESS(
            f'\n  📊 Total: {created_count} creadas, {updated_count} actualizadas'
        ))
