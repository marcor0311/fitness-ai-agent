# Almacenamiento de datos

Dos copias con responsabilidades distintas:

- **On-premise (Mac, SQLite en `data/fitness.db`)**: la copia completa. Es la fuente de verdad del historial, de los análisis y de los reportes.
- **Nube (Cloudflare D1)**: solo lo que hace falta para recibir entrenamientos, servir el enlace del reporte, evitar correos duplicados y reconstruir las vistas de historial.

El análisis corre en la Mac porque Sign in with ChatGPT no se puede alojar en la nube. SQLite local y D1 comparten el mismo dialecto, así que el esquema se mantiene parecido en los dos lados.

## Qué historial usa cada sección del reporte

| Sección | Dato que necesita | Alcance |
| --- | --- | --- |
| Performance Change, Exercise Intelligence, Progressive overload | Entrenamiento anterior de la misma rutina con todas sus series | Solo el anterior |
| Posición del ejercicio | Captura de Hevy Web o `completed_at` de ese entrenamiento anterior | Solo el anterior |
| Récords personales y base histórica por ejercicio | Todas las series de cada ejercicio, en cualquier rutina | Todo el historial |
| Muscle workload vs history (30d, 3m, 1y, all) | Por entrenamiento de cualquier rutina: fecha, sets por músculo primario, duración y volumen | Todo el historial |
| Tendencias de volumen, reps y duración | Por entrenamiento de la misma rutina: fecha, volumen, reps y duración | Todo el historial |
| Distribución muscular | Catálogo de ejercicios: músculo primario y tipo de carga | Siempre |
| Pulso y demanda por ejercicio | Captura de Hevy Web de la sesión | Solo la actual |
| Comparación contra reportes anteriores | Hechos y análisis de reportes previos de la rutina | Últimos N |

El detalle serie por serie solo lo necesitan los récords, la base histórica y la comparación con el entrenamiento anterior. El radar y las tendencias se calculan con un resumen por entrenamiento de unos 200 bytes.

## On-premise: `data/fitness.db`

| Tabla | Contenido |
| --- | --- |
| `workouts` | Entrenamiento completo de Hevy, con rutina, fechas, huella, origen (`hevy`, `webhook`) y `deleted_at` |
| `exercise_templates` | Catálogo de Hevy, incluidos los ejercicios personalizados |
| `heart_rate` | Capturas de Hevy Web: `completed_at` de cada serie para todos los entrenamientos y, solo cuando se capturó como último del perfil, la biometría. Una captura con pulso nunca se reemplaza |
| `reports` | Una fila por versión de cada reporte: versión del análisis, huella, contexto con hechos, análisis de la IA, metadatos del modelo y fecha |
| `deliveries` | Estado de envío por entrenamiento (`analyzed`, `sending`, `sent`, `uncertain`, `failed`) |

Fuera de la base, siguen en `data/` las preferencias, `gyms.json`, las rutinas exportadas y los respaldos. El archivo se crea con permisos `600` y queda fuera de Git. El respaldo off-site es una copia cifrada del archivo, por ejemplo en Time Machine.

Las ediciones de Hevy generan una versión nueva del reporte y conservan la anterior. No se borra nada por antigüedad.

## Nube: D1

| Tabla | Para qué | Retención |
| --- | --- | --- |
| `webhook_events` | Recibir y reintentar avisos de Hevy | Hasta procesarse, más unos días |
| `workouts` | Entregar los entrenamientos nuevos a la Mac | Hasta que la Mac confirma la descarga |
| `workout_reports` | `report_json` y `chart_html`, lo único que lee la página del enlace | 30 días, igual que el enlace |
| `deliveries` | Evitar correos duplicados desde cualquier máquina | Siempre |
| `workout_summaries` | Resumen por entrenamiento de todo el historial para radar y tendencias | Siempre |
| `routine_baselines` | Último entrenamiento completo de cada rutina con su orden de ejercicios | Se reemplaza con cada sesión |
| `exercise_templates` | Catálogo de ejercicios | Se refresca al aparecer uno nuevo |

`charts` y la ruta `/hr/{token}` se retiran: la gráfica vive solo en `workout_reports.chart_html` y vence con el enlace.

## Sincronización

1. Hevy avisa al Worker, que guarda el entrenamiento en D1. En ese momento también pide el pulso al perfil público de Hevy Web (una petición, sin reintentos) y, si el entrenamiento sigue siendo el último del perfil, lo adjunta como `enrichment`. Si falla, el entrenamiento se guarda igual, sin pulso.
2. La Mac lo descarga a SQLite y confirma. Recién entonces D1 puede borrar el entrenamiento completo.
3. La Mac calcula con el historial local, guarda la versión del reporte y publica en D1 el reporte, el resumen y la base de la rutina.
4. Antes de enviar el correo, la entrega queda registrada en los dos lados.

Si se pierde la Mac, se reconstruye con `store backfill` desde Hevy y D1 conserva las entregas. Si se pierde D1, la Mac vuelve a publicar desde SQLite.

## Implementación por etapas

1. Hecho: SQLite local, importación de los archivos existentes y carga inicial desde Hevy: `store import`, `store backfill`, `store status`.
2. Hecho: `coach run` lee el historial y el catálogo de SQLite. Si la base nunca tuvo una carga completa, la hace una vez. Después cada ejecución pide a Hevy solo el entrenamiento nuevo y los ejercicios que falten en el catálogo. Guarda cada versión del reporte y cada estado de entrega en SQLite, además del registro `data/coach/<id>.json`.
3. Hecho en código, pendiente de desplegar: confirmación de descarga (`POST /api/workouts/ack`), retención por cron, tablas `deliveries`, `workout_summaries`, `routine_baselines` y `exercise_templates`, retiro de `charts` y de `heart-rate --publish`. `store push` sube el historial resumido.
4. Hecho: antes de analizar, `coach run` agrega el hecho `history.reports` con los últimos tres reportes de la rutina, del más reciente al más viejo, leídos de SQLite. Incluye el cambio de rendimiento, el cambio por ejercicio y, si el modelo los escribió, el titular, los títulos del veredicto y las oportunidades. El analista lo usa para hablar de patrones entre sesiones y para retomar oportunidades anteriores. [Implementación](../../fitness_agent/coach/memory.py)
5. Hecho: `store captures` trae de Hevy Web (`GET /workout/{id}`, primero en mayúsculas y luego en minúsculas, porque distingue la capitalización) la hora de cada serie de los entrenamientos sin captura. Va del más reciente al más viejo, una petición cada 3 segundos (unas 100 por ventana de 5 minutos), se detiene ante un 429 sin reintentar y la siguiente ejecución sigue con lo que falte. El pulso no se puede recuperar así: solo `heart-rate <id>` lo trae, mientras el entrenamiento sea el último del perfil. `store import` también lee `data/hevy-web/`.
6. Hecho: `store reports` guarda la versión determinista (sin texto del modelo) del reporte de cada sesión pasada, para que `history.reports` tenga contra qué comparar desde el primer análisis. No reemplaza reportes con texto del modelo ni toca entregas.
7. Hecho: antes de analizar un entrenamiento nuevo, `coach run` pide el pulso al perfil público de Hevy Web si no tiene una captura con pulso guardada. Es una sola petición, sin reintentos, y solo funciona mientras sea el último entrenamiento del perfil. Si falla, el reporte sale sin la sección de pulso y se usa la captura de orden que haya. Necesita `HEVY_USERNAME` en `.env`.
8. Hecho en código, pendiente de desplegar: el Worker captura el pulso al llegar el webhook (`cloudflare/src/pulse.ts`), con el mismo formato que `snapshot_from_chart`. Necesita los secretos `HEVY_WEB_API_KEY` y `HEVY_USERNAME`; sin ellos no pide nada. Así el pulso no depende de cuándo corra `coach run` en la Mac; el paso 7 queda como respaldo.
