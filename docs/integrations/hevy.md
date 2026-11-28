# Integración con Hevy

## API pública de desarrolladores

Base usada por el repo `https://api.hevyapp.com/v1`. El cliente Python y el Worker envían el encabezado `api-key` con la clave personal de Hevy Pro. Las respuestas aceptadas son JSON. Las listas piden `page` a partir de 1 y `pageSize`. El cliente valida el número de página y rechaza IDs repetidos, que pueden indicar que el historial cambió durante la lectura. [Referencia de endpoints](https://developers.hevy.com/docs) · [Autenticación](https://developers.hevy.com/authentication)

| Método y recurso | Consumidor | Uso |
| --- | --- | --- |
| `GET /v1/workouts` | Python | Historial paginado para revisión y reportes locales. Usa 10 elementos por página. |
| `GET /v1/workouts/{workoutId}` | Worker y Python | Recuperar un entrenamiento por ID. El Worker consulta únicamente el ID recibido en el webhook. |
| `GET /v1/routines` | Python | Seleccionar las rutinas activas B, D y E y resolver exportaciones. Usa 10 elementos por página. |
| `GET /v1/routines/{routineId}` | Python | Leer la versión completa, comparar una edición y verificar lo guardado. |
| `PUT /v1/routines/{routineId}` | Python | Aplicar una edición explícita con `routine apply --confirm`. Comprueba versión, guarda un respaldo y vuelve a leer el resultado. |
| `GET /v1/exercise_templates` | Python | Catálogo de ejercicios, equipos y músculos para el gimnasio. Usa 100 elementos por página. |
| `GET /v1/exercise_templates/{exerciseTemplateId}` | Python | Completar metadatos de ejercicios concretos. |

Implementación en [cliente Python](../../fitness_agent/hevy.py) y [consumidor del webhook](../../cloudflare/src/workouts.ts). El [Worker](worker.md) recibe el webhook personal de Hevy. El payload observado contiene `workoutId` y el encabezado `Authorization` configurado al suscribirse. El webhook para aplicaciones OAuth que documenta Hevy tiene otro contrato. [Hevy Developers](https://developers.hevy.com/)

La API pública aporta los datos del registro de entrenamiento, incluidos kilos, repeticiones, notas, series y fechas. El índice de un ejercicio representa su posición en el registro de Hevy. La posición de ejecución del reporte se verifica con marcas de fin de series. La API pública de desarrolladores no expone la biometría del wearable. [Alcance de la API pública](https://help.hevyapp.com/hc/en-us/articles/44834585028375-How-to-Access-and-Use-the-Hevy-API)
