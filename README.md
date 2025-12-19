# 🌊 HydroAssist Backend

Backend de la aplicación HydroAssist - Sistema de Gestión de Emergencias Hídricas para La Plata, Argentina.

## 🏗️ Tecnologías

- **Django 4.2+** - Framework web principal
- **Django REST Framework** - API REST
- **PostGIS** - Base de datos geoespacial
- **PostgreSQL 14+** - Base de datos relacional
- **GeoDjango** - Extensión para datos geoespaciales

## 📋 Requisitos Previos

- Python 3.10+
- PostgreSQL 14+ con extensión PostGIS
- pip y virtualenv

## 🚀 Instalación y Configuración

### 1. Clonar el repositorio

```bash
git clone <tu-repositorio-url>
cd backend
```

### 2. Crear y activar entorno virtual

```bash
python -m venv venv
source venv/bin/activate  # En Linux/Mac
# o
venv\Scripts\activate  # En Windows
```

### 3. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 4. Configurar base de datos PostgreSQL

```sql
-- Conectarse a PostgreSQL como superusuario
sudo -u postgres psql

-- Crear base de datos y usuario
CREATE DATABASE hydroassist_db;
CREATE USER hydro_user WITH PASSWORD 'tu_password';
ALTER ROLE hydro_user SET client_encoding TO 'utf8';
ALTER ROLE hydro_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE hydro_user SET timezone TO 'UTC';
GRANT ALL PRIVILEGES ON DATABASE hydroassist_db TO hydro_user;

-- Conectarse a la base de datos
\c hydroassist_db

-- Habilitar PostGIS
CREATE EXTENSION postgis;
CREATE EXTENSION postgis_topology;

-- Verificar instalación
SELECT PostGIS_Version();
```

### 5. Configurar variables de entorno

Crear archivo `.env` en el directorio raíz del backend:

```bash
# Database settings
DB_NAME=hydroassist_db
DB_USER=hydro_user
DB_PASSWORD=tu_password
DB_HOST=localhost
DB_PORT=5432
USE_POSTGIS=True

# Django settings
SECRET_KEY=tu-secret-key-aqui
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1

# API URLs
CHATBOT_URL=http://localhost:5000
```

### 6. Ejecutar migraciones

```bash
python manage.py makemigrations
python manage.py migrate
```

### 7. Cargar datos iniciales GeoJSON

```bash
# Cargar todos los datos
python manage.py load_geojson_data --all

# O cargar selectivamente
python manage.py load_geojson_data --refugios
python manage.py load_geojson_data --zonas-riesgo
```

### 8. Crear superusuario (opcional)

```bash
python manage.py createsuperuser
```

### 9. Ejecutar servidor de desarrollo

```bash
python manage.py runserver
```

El servidor estará disponible en `http://localhost:8000`

## 📊 Datos Geoespaciales

El sistema incluye datos GeoJSON de La Plata:

- **Refugios** (`refugios.geojson`): 3 refugios de emergencia
- **Zonas de Riesgo** (`zonas_riesgo.geojson`): 17 zonas clasificadas por nivel
- **Cuencas** (`cuencas.geojson`): 4 cuencas hidrográficas
- **Infraestructura Crítica** (`infraestructura_critica.geojson`): Hospitales, comisarías, etc.

## 🗺️ API Endpoints

### Refugios
- `GET /api/shelters/` - Lista de refugios
- `GET /api/shelters/{id}/` - Detalle de refugio
- `POST /api/shelters-near/` - Refugios cercanos a ubicación

### Zonas de Riesgo
- `GET /api/risk-zones/` - Lista de zonas de riesgo
- `GET /api/risk-zones/{id}/` - Detalle de zona

### Reportes de Emergencia
- `GET /api/emergency-reports/` - Lista de reportes
- `POST /api/emergency-reports/` - Crear reporte
- `GET /api/emergency-reports/{id}/` - Detalle de reporte

### Chat
- `POST /api/chat/` - Enviar mensaje al chatbot

### Mapa
- `GET /api/map-data/` - Datos completos para el mapa
- `POST /api/nearby/` - Ubicaciones cercanas
- `POST /api/risk-assessment/` - Evaluación de riesgo

## 🧪 Testing

```bash
# Ejecutar tests
python manage.py test

# Con coverage
coverage run --source='.' manage.py test
coverage report
```

## 📁 Estructura del Proyecto

```
backend/
├── hydroassist_backend/     # Configuración principal
│   ├── settings.py
│   ├── urls.py
│   └── wsgi.py
├── geo_emergency/           # App principal
│   ├── models.py           # Modelos con PostGIS
│   ├── views.py            # Vistas y endpoints
│   ├── serializers.py      # Serializers DRF
│   ├── management/
│   │   └── commands/
│   │       ├── load_geojson_data.py
│   │       ├── refugios.geojson
│   │       ├── zonas_riesgo.geojson
│   │       ├── cuencas.geojson
│   │       └── infraestructura_critica.geojson
│   └── migrations/
├── manage.py
├── requirements.txt
├── .env
└── .gitignore
```

## 🔧 Comandos de Gestión Personalizados

### Cargar datos GeoJSON

```bash
# Cargar todos los datos
python manage.py load_geojson_data --all

# Cargar con limpieza previa
python manage.py load_geojson_data --all --clear

# Cargar solo refugios
python manage.py load_geojson_data --refugios

# Cargar solo zonas de riesgo
python manage.py load_geojson_data --zonas-riesgo
```

## 🌐 CORS

El backend está configurado para aceptar peticiones desde:
- `http://localhost:3000` (React frontend)
- `http://localhost:8000` (Django admin)

Para modificar, edita `CORS_ALLOWED_ORIGINS` en `settings.py`.

## 📝 Modelos Principales

### Shelter (Refugio)
- Ubicación: `PointField` (PostGIS)
- Capacidad y ocupación actual
- Información de contacto

### RiskZone (Zona de Riesgo)
- Área: `PolygonField` (PostGIS)
- Nivel de riesgo: low, medium, high, critical
- Cuenca hidrográfica asociada
- Población aproximada

### EmergencyReport (Reporte de Emergencia)
- Ubicación: `PointField` (PostGIS)
- Tipo de evento: inundación, sequía, etc.
- Severidad y estado
- Información del reportante

## 🔐 Seguridad

- Variables sensibles en `.env` (no versionado)
- CORS configurado para orígenes específicos
- CSRF protection habilitado
- Django security middleware activo

## 📄 Licencia

[Tu licencia aquí]

## 👥 Contribuir

[Instrucciones de contribución]

## 📧 Contacto

[Tu información de contacto]
