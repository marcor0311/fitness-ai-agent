# Integración con Hevy

## API pública de desarrolladores

Base usada por el repo `https://api.hevyapp.com/v1`. El cliente Python y el Worker envían el encabezado `api-key` con la clave personal de Hevy Pro. Las respuestas aceptadas son JSON. Las listas piden `page` a partir de 1 y `pageSize`. El cliente valida el número de página y rechaza IDs repetidos, que pueden indicar que el historial cambió durante la lectura. [Referencia de endpoints](https://developers.hevy.com/docs) · [Autenticación](https://developers.hevy.com/authentication)

| Método y recurso | Consumidor | Uso |
| --- | --- | --- |
| `GET /v1/workouts` | Python | Historial paginado para revisión, comparaciones del coach y reportes locales. Usa 10 elementos por página. |
| `GET /v1/workouts/{workoutId}` | Worker y Python | Recuperar un entrenamiento por ID. El Worker consulta únicamente el ID recibido en el webhook. |
| `GET /v1/routines` | Python | Seleccionar las rutinas activas B, D y E y resolver exportaciones. Usa 10 elementos por página. |
| `GET /v1/routines/{routineId}` | Python | Leer la versión completa, comparar una edición y verificar lo guardado. |
| `PUT /v1/routines/{routineId}` | Python | Aplicar una edición explícita con `routine apply --confirm`. Comprueba versión, guarda un respaldo y vuelve a leer el resultado. |
| `GET /v1/exercise_templates` | Python | Catálogo de ejercicios, equipos y músculos para el coach y el gimnasio. Usa 100 elementos por página. |
| `GET /v1/exercise_templates/{exerciseTemplateId}` | Python | Completar metadatos de ejercicios concretos. |

Límites: 1.000 solicitudes cada 5 minutos por IP, en ventanas fijas, y 20 `PUT /v1/routines/{id}` cada 5 minutos por cuenta. Un 429 llega sin cuerpo y sin `Retry-After`. El cliente Python no reintenta un 429: se detiene y pide esperar 5 minutos. Solo reintenta errores 5xx y fallas de red. El Worker reprograma un 429 para dentro de 5 minutos como mínimo. Las tareas automáticas evitan los minutos en punto, como pide Hevy: el cron del Worker corre en `2-59/5` y `coach install` elige un desfase aleatorio de 1 a 4 minutos. Una carga completa con `store backfill` hace unas 30 solicitudes.

Implementación en [cliente Python](../../fitness_agent/hevy.py) y [consumidor del webhook](../../cloudflare/src/workouts.ts). El agente usa el webhook personal de Hevy como entrada a [su propio Worker](worker.md). El payload observado contiene `workoutId` y el encabezado `Authorization` configurado al suscribirse. El webhook para aplicaciones OAuth que documenta Hevy tiene otro contrato. [Hevy Developers](https://developers.hevy.com/)

La API pública aporta los datos del registro de entrenamiento, incluidos kilos, repeticiones, notas, series y fechas. El índice de un ejercicio representa su posición en el registro de Hevy. La posición de ejecución del reporte se verifica con marcas de fin de series. La API pública de desarrolladores no expone la biometría del wearable. [Alcance de la API pública](https://help.hevyapp.com/hc/en-us/articles/44834585028375-How-to-Access-and-Use-the-Hevy-API)

## API interna de Hevy Web

Es el contrato observado por el cliente [hevy_web.py](../../fitness_agent/hevy_web.py). Hevy no lo publica como API para desarrolladores y puede cambiar. Las lecturas solo acceden a datos que Hevy Web expone sin iniciar sesión. El adaptador envía el identificador de su cliente Web y la hora Unix en encabezados, sin usar la clave personal de la API pública ni cookies.

| Método y recurso en `https://api.hevyapp.com` | Datos que lee el código | Uso |
| --- | --- | --- |
| `GET /public_user_profile/{username}` | `last_workout`, ID, hora de inicio y fin, ejercicios, `sets[].completed_at` y `biometrics` cuando están presentes | `heart-rate <id>` verifica que el último entrenamiento tenga ese ID y guarda su captura. |
| `GET /workout/{workoutId}` | Detalle de un entrenamiento público, incluidos `sets[].completed_at` cuando están disponibles | Distingue mayúsculas: cada entrenamiento conserva el ID como lo creó el dispositivo y la API oficial lo da en minúsculas, así que se prueba en mayúsculas y luego en minúsculas. `store captures` la usa para guardar el orden de todo el historial; el coach lee sus comparaciones desde esas capturas locales. |

El perfil solo aporta biometría del último entrenamiento visible. El detalle público por ID no aporta las muestras de pulso. La captura privada `data/heart-rate/<id>.json` conserva ID, fechas, datos biométricos disponibles y marcas de fin agrupadas por ejercicio. El coach exige que ID e intervalo coincidan antes de usar una captura para el entrenamiento actual. Sin marcas suficientes, presenta la posición como no disponible. Sin captura de pulso, el resto del análisis sigue funcionando.

Ambas lecturas se hacen en el cliente Python, con tiempo máximo de 30 segundos, sin redirecciones y con un solo intento. Un 401, 403, 404 o 429 se devuelve a quien inició la captura. La apertura de un reporte publicado consulta D1 y sus recursos estáticos. El navegador no consulta estas rutas internas para reconstruir el reporte.
