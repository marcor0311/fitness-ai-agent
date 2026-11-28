# Arquitectura

## Entrenamientos y reportes

![Flujo entre Hevy, Cloudflare, el agente y el reporte](diagrams/lift-intelligence.svg)

1. Hevy envía el `workoutId` por webhook. El Worker guarda el evento en D1 antes de confirmar, consulta `GET /v1/workouts/{workoutId}` en la API oficial de Hevy y guarda la sesión. Un cron recupera pendientes y reservas vencidas. [Flujo de recepción](diagrams/workout-ingestion.svg)
2. En el diseño objetivo, el agente consume las sesiones del Worker. El catálogo y el entorno de ejecución quedan por definir. El agente genera el reporte con las métricas calculadas en Python.
3. El coach publica el reporte y la gráfica disponible. D1 conserva los datos privados. El Worker devuelve un enlace firmado y el contenido de la notificación. El coach registra el estado antes de intentar el envío por Gmail para evitar duplicados.
4. El enlace abre la aplicación React. La página privada y la vista previa autónoma comparten las mismas secciones, el orbe y el contrato de datos. El iframe de frecuencia preserva la gráfica interactiva original.

`coach run` lee el historial y el catálogo de la copia local en SQLite y solo pide a Hevy el entrenamiento nuevo. [Almacenamiento](data-storage.md) [Implementación actual](../../fitness_agent/coach/runner.py)

## Límites de código

| Carpeta | Responsabilidad |
| --- | --- |
| [`fitness_agent/commands/`](../../fitness_agent/commands/) | Uso local. El CLI interpreta argumentos y deriva a sincronización, rutinas, coach, gimnasio o captura de pulso. |
| [`fitness_agent/coach/`](../../fitness_agent/coach/) | Métricas, interpretación validada, adaptación al contrato y coordinación de publicación y correo. |
| [`cloudflare/src/`](../../cloudflare/src/) | Worker TypeScript. `worker.ts` enruta, `workouts.ts` recibe y recupera eventos, `reports.ts` publica y autoriza reportes, `state.ts` guarda entregas, resúmenes y bases, y aplica la retención. |
| [`shared/`](../../shared/) | Contrato, validación de entrada, notificación y tema de frecuencia usados por más de un entorno. |
| [`frontend/`](../../frontend/) | React y TypeScript. `src/` contiene las piezas del reporte, `web/` las entradas privada y autónoma, `gym/` las interfaces locales 3D y `tools/orb-editor/` el editor del orbe. |

## Rutinas y gimnasio

`sync` mantiene una copia local de B, D y E en `data/`. Las preferencias, rutinas exportadas, planos y respaldos se quedan en el equipo. `routine apply --confirm` es la única escritura a Hevy, con comparación de versión, respaldo y relectura.

`gym space` edita el inventario y el plano de casillas. React monta la interfaz y un controlador TypeScript gestiona Three.js, el canvas del plano y las interacciones de alta frecuencia. Python valida el formato persistido y guarda el inventario. `gym graph` calcula distancias, grupos y orden de ejercicios. `gym path` presenta el cálculo en 3D desde esa misma fuente. Las rutas del gimnasio se sirven en loopback y requieren el token de la sesión local para leer o grabar datos.

- [API pública e interna de Hevy](../integrations/hevy.md)
- [API del Worker y del gimnasio](../integrations/worker.md)
- [Operación y pruebas](../operations/runbook.md)
