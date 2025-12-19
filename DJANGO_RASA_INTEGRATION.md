# Integración Django Backend con Rasa

## Resumen de Cambios

El backend de Django ahora se comunica directamente con Rasa Server (puerto 5005) en lugar de un servidor Flask simulado.

## Arquitectura Actualizada

```
┌──────────────┐
│   Frontend   │
│   React      │
└──────┬───────┘
       │ HTTP POST /api/chat/
       ▼
┌──────────────────────┐
│  Django Backend      │
│  (puerto 8000)       │
│                      │
│  - Recibe mensaje    │
│  - Valida datos      │
│  - Genera sender_id  │
└──────┬───────────────┘
       │ POST /webhooks/rest/webhook
       ▼
┌──────────────────────┐
│   Rasa Server        │
│   (puerto 5005)      │
│                      │
│  - Procesa NLU       │
│  - Ejecuta diálogo   │
│  - Llama acciones    │
└──────┬───────────────┘
       │ (comunicación interna)
       ▼
┌──────────────────────┐
│  Action Server       │
│  (puerto 5055)       │
│                      │
│  - Ejecuta actions.py│
└──────┬───────────────┘
       │ API calls
       ▼
┌──────────────────────┐
│  Django API          │
│  (puerto 8000)       │
│                      │
│  - /api/geo/nearby/  │
│  - /api/geo/risk/    │
│  - /api/report/      │
└──────────────────────┘
```

## Cambios Realizados

### 1. `settings.py`

**Antes:**
```python
CHATBOT_URL = os.getenv('CHATBOT_URL', 'http://localhost:5000')  # Flask
```

**Ahora:**
```python
RASA_SERVER_URL = os.getenv('RASA_SERVER_URL', 'http://localhost:5005')
RASA_ACTION_SERVER_URL = os.getenv('RASA_ACTION_SERVER_URL', 'http://localhost:5055')
```

**CORS actualizado:**
```python
CORS_ALLOWED_ORIGINS = [
    "http://localhost:3000",  # Frontend React
    "http://localhost:5005",  # Rasa Server
]
```

### 2. `views.py` - `chat_endpoint()`

#### Cambios principales:

**a) Formato de Request a Rasa:**
```python
# Antes (Flask con contexto enriquecido):
context = {
    'message': message,
    'user_location': user_location,
    'nearby_shelters': [...],
    'risk_zones': [...],
    'emergency_level': 'high'
}

# Ahora (Rasa formato estándar):
rasa_request = {
    "sender": sender_id,  # UUID generado por sesión
    "message": message
}
```

**b) Endpoint de Rasa:**
```python
# Antes:
f"{chatbot_url}/chat"

# Ahora:
f"{rasa_url}/webhooks/rest/webhook"
```

**c) Procesamiento de Response:**
```python
# Rasa devuelve lista de mensajes:
[
    {"recipient_id": "user_123", "text": "Mensaje 1"},
    {"recipient_id": "user_123", "text": "Mensaje 2"}
]

# Django combina múltiples respuestas:
bot_messages = [msg['text'] for msg in rasa_data if 'text' in msg]
combined_message = '\n\n'.join(bot_messages)
```

**d) Gestión de Sesión:**
```python
# Genera sender_id único por sesión del navegador
sender_id = request.session.get('chat_session_id')
if not sender_id:
    import uuid
    sender_id = str(uuid.uuid4())
    request.session['chat_session_id'] = sender_id
```

Este `sender_id` permite a Rasa:
- Mantener contexto de conversación
- Trackear slots entre mensajes
- Aplicar políticas de diálogo correctamente

### 3. Flujo de Datos

#### Mensaje Simple (sin custom actions):

```
1. Usuario: "Hola"
2. Frontend → Django: POST /api/chat/ {"message": "Hola"}
3. Django → Rasa: POST /webhooks/rest/webhook {"sender": "uuid", "message": "Hola"}
4. Rasa procesa intent "greet" → ejecuta utter_greet
5. Rasa → Django: [{"text": "¡Hola! Soy HydroAssist..."}]
6. Django → Frontend: {"message": "¡Hola! Soy HydroAssist...", "response": "..."}
```

#### Mensaje con Custom Action (consulta refugios):

```
1. Usuario: "Necesito un refugio en La Plata"
2. Frontend → Django: POST /api/chat/ {"message": "...", "user_location": {...}}
3. Django → Rasa: POST /webhooks/rest/webhook {"sender": "uuid", "message": "..."}
4. Rasa detecta intent "buscar_refugio" + entidad "La Plata"
5. Rasa ejecuta policy → llama action_buscar_refugio
6. Rasa → Action Server (interno): ejecutar action_buscar_refugio
7. Action Server → Django API: GET /api/geo/nearby/?lat=-34.92&lon=-57.95&type=shelter
8. Django API → Action Server: {...refugios...}
9. Action Server procesa y genera mensaje
10. Action Server → Rasa: mensaje formateado con refugios
11. Rasa → Django: [{"text": "🏠 Encontré 3 refugios cercanos..."}]
12. Django enriquece con geojson (opcional para mapa)
13. Django → Frontend: {"message": "...", "geojson": [...], "center": {...}}
```

## Variables de Entorno

Crea un archivo `.env` en el directorio `backend/`:

```bash
# Django
SECRET_KEY=tu-secret-key-aqui
DEBUG=True

# Database
USE_POSTGIS=False

# Rasa Integration
RASA_SERVER_URL=http://localhost:5005
RASA_ACTION_SERVER_URL=http://localhost:5055

# CORS (desarrollo)
ALLOWED_HOSTS=*
```

## Iniciar el Sistema

### Terminal 1: Django Backend
```bash
cd /home/pablo/UTN/PS/2025/desarrollo/hydroassist/backend
python manage.py runserver
```

### Terminal 2: Rasa Server
```bash
cd /home/pablo/UTN/PS/2025/desarrollo/hydroassist/chatbot
source venv/bin/activate
rasa run --enable-api --cors "*" --port 5005
```

### Terminal 3: Rasa Action Server
```bash
cd /home/pablo/UTN/PS/2025/desarrollo/hydroassist/chatbot
source venv/bin/activate
rasa run actions --port 5055
```

### Terminal 4: Frontend (opcional)
```bash
cd /home/pablo/UTN/PS/2025/desarrollo/hydroassist/frontend
npm start
```

## Testing

### 1. Test Rasa directamente:
```bash
curl -X POST http://localhost:5005/webhooks/rest/webhook \
  -H "Content-Type: application/json" \
  -d '{"sender": "test", "message": "Hola"}'
```

### 2. Test Django endpoint:
```bash
curl -X POST http://localhost:8000/api/chat/ \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Necesito un refugio",
    "user_location": {"lat": -34.9205, "lng": -57.9536}
  }'
```

### 3. Test desde Frontend:
Abre el navegador en `http://localhost:3000` y envía mensajes en el chat.

## Ventajas de la Nueva Arquitectura

### ✅ Antes (Flask simulado):
- ❌ Flask simulaba comportamiento de Rasa
- ❌ Lógica de intenciones hardcodeada en Python
- ❌ Sin capacidad de aprendizaje
- ❌ Contexto manejado manualmente
- ❌ Difícil de mantener y escalar

### ✅ Ahora (Rasa nativo):
- ✅ NLU real con machine learning
- ✅ Entrenamiento con datos reales (`nlu.yml`)
- ✅ Gestión de diálogo con políticas
- ✅ Tracking de contexto automático
- ✅ Fácil de extender y mejorar
- ✅ Custom actions con acceso a Django API

## Debugging

### Ver logs de Rasa:
```bash
rasa run --enable-api --debug
```

### Ver logs de Action Server:
```bash
rasa run actions --debug
```

### Ver requests en Django:
Django automáticamente muestra requests en la terminal donde corre `runserver`.

### Verificar conexiones:
```bash
# Health check Rasa
curl http://localhost:5005/

# Health check Action Server
curl http://localhost:5055/health

# Health check Django
curl http://localhost:8000/api/status/
```

## Troubleshooting

### Error: "rasa_unavailable"
- Verifica que Rasa Server esté corriendo en puerto 5005
- Revisa logs de Rasa con `--debug`

### Error: "Action server not running"
- Inicia action server: `rasa run actions`
- Verifica `endpoints.yml` apunta a `http://localhost:5055/webhook`

### Error: Django API no responde desde Action Server
- Verifica que Django esté en puerto 8000
- Revisa CORS settings en `settings.py`
- Confirma que `DJANGO_API_URL` en `actions.py` sea correcta

### Sesión no mantiene contexto
- Verifica que Django sessions esté configurado
- Confirma que el `sender_id` se genere y persista correctamente
- Revisa que Rasa tracker store esté configurado (default: InMemory)

## Próximos Pasos

1. **Mejorar NLU**: Agregar más ejemplos de entrenamiento en `nlu.yml`
2. **Expandir Stories**: Crear flujos conversacionales más complejos
3. **Optimizar Actions**: Mejorar respuestas de custom actions
4. **Agregar Tracking**: Implementar analytics de conversaciones
5. **Producción**: Configurar Nginx, Supervisor, logging robusto

## Referencias

- [Rasa HTTP API](https://rasa.com/docs/rasa/pages/http-api)
- [Rasa Custom Actions](https://rasa.com/docs/rasa/custom-actions)
- [Django REST Framework](https://www.django-rest-framework.org/)
