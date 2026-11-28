# API del Worker y del gimnasio local

## Worker de Cloudflare

El Worker sirve una sola cuenta de Hevy. Los secretos de entrada, lectura y publicación son valores completos distintos del encabezado `Authorization`. La firma de enlaces usa `REPORT_SIGNING_KEY` por separado. [Configuración del Worker](../../cloudflare/README.md)

| Método y ruta | Acceso | Solicitud y respuesta |
| --- | --- | --- |
| `GET /health` | Público | `200 {"ok":true}` si el Worker responde. |
| `POST /webhooks/hevy` | `HEVY_WEBHOOK_AUTH` | JSON con `workoutId` UUID, hasta 4 KiB. Guarda el evento en D1 antes de confirmar con `200 {"ok":true}`. Las reentregas no duplican el evento. |
| `GET /api/workouts?cursor=0` | `READ_API_AUTH` | Devuelve `{workouts, cursor, has_more}` con hasta 50 entrenamientos por secuencia. Persistir los resultados antes de avanzar el cursor. |
| `POST /api/workouts/ack` | `READ_API_AUTH` | JSON `{cursor}`. Borra los entrenamientos completos hasta ese cursor, una vez que el agente los guardó en SQLite. Devuelve `{deleted}`. Las secuencias no se reutilizan, así que el cursor sigue siendo válido. |
| `GET`/`PUT /api/deliveries/{id}` | `CHART_UPLOAD_AUTH` | Estado de envío `{status, gmail_message_id}`. Un estado `sent` o `uncertain` no vuelve a uno reintentable. El coach lo consulta y marca `sending` antes de mandar el correo. |
| `PUT /api/summaries` | `CHART_UPLOAD_AUTH` | `{summaries: [{workout_id, routine_id, start_time, summary}]}`, hasta 2 MiB. Resumen por entrenamiento para radar y tendencias. |
| `PUT /api/baselines/{routineId}` | `CHART_UPLOAD_AUTH` | `{workout, order}`, hasta 512 KiB. Última sesión completa de la rutina. Una sesión más vieja no reemplaza a una más nueva. |
| `PUT /api/exercise-templates` | `CHART_UPLOAD_AUTH` | `{templates: [...]}`, hasta 2 MiB. Catálogo de ejercicios usado. |
| `PUT /api/reports/{id}` | `CHART_UPLOAD_AUTH` | JSON `{report, chart}` hasta 768 KiB. `report` sigue el contrato y `chart` es HTML completo o `null`. Valida y guarda el informe en D1. Devuelve `{url, html, text}` para la notificación. |
| `GET /report` | Público | Shell React. El enlace que recibe el usuario lleva el token después de `#`. |
| `POST /report/session` | Token firmado, con `Origin` del Worker | JSON `{token}`, hasta 512 bytes. Devuelve `{path}` y una cookie `Secure; HttpOnly; SameSite=Strict` limitada al reporte. |
| `GET /report/{id}` | Cookie del reporte | Shell del reporte autorizado. |
| `GET /report/{id}/data` | Cookie del reporte | JSON validado y guardado para el entrenamiento. |
| `GET /report/{id}/chart` | Cookie del reporte | Gráfica original guardada. `?appearance=report` aplica el tema del informe. |
| `GET /assets/{archivo}` | Público | CSS y JS compilados. El build del Worker no incorpora las capturas privadas ni la muestra local. |

El enlace al informe vence en 30 días y el cron borra el reporte y su gráfica al cumplirse ese plazo. También borra los eventos del webhook 7 días después de procesarlos. Cada lectura de reporte o gráfica embebida verifica firma, origen, vencimiento, ID y propietario en D1. Una firma inválida, vencida o fuera de alcance produce 404. El navegador abre el reporte servido por el Worker. Gmail se llama desde el coach local después de la publicación.

El [tipo compartido](../../shared/report.ts) define el contenido y el [validador](../../shared/report-validation.ts) comprueba la estructura y relaciones como totales de sets, IDs de ejercicios, posiciones y rangos de frecuencia. Los estados incompatibles o sin medición se representan explícitamente con estados de comparación, valores nulos o campos opcionales. No incluir credenciales, enlaces firmados ni capturas personales en las muestras del frontend.

## API local del gimnasio

El CLI sirve cada interfaz en `127.0.0.1`. Comprueba el encabezado `Host` para HTML, recursos y JSON. Los endpoints de datos también requieren `X-Editor-Token`, obtenido del fragmento `#token=…` que imprime el CLI. El editor y el visor usan puertos distintos por defecto.

| Método y ruta | Comando | Función |
| --- | --- | --- |
| `GET /api/state` | `gym space` | Inventario, catálogo, modelos 3D y ejercicios de las rutinas. Un archivo anterior sin modelo recibe una inferencia para la sesión. |
| `POST /api/save` | `gym space` | Recibe `{inventory}`, valida plano y estaciones, guarda un respaldo por sesión y escribe el archivo de forma atómica. Devuelve `{saved_at}` o 409 si el inventario cambió externamente. |
| `GET /api/path` | `gym path` | Recorrido actual y propuesto por rutina, estaciones, pares cercanos, paredes y pasos caminables. La página tiene acceso de lectura. |

[Contratos del frontend del gimnasio](../../frontend/gym/api.ts) · [Servidor del editor](../../fitness_agent/gym_space.py) · [Servidor del visor](../../fitness_agent/gym_path.py)
