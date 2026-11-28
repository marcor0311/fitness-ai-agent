# Arquitectura

## Entrenamientos y reportes

```mermaid
flowchart LR
    hevy["Hevy · API pública"] -->|Aviso y detalle| worker["Cloudflare Worker · TypeScript"]
    worker <--> d1[("D1 · eventos, entrenamientos y reportes")]
    worker -->|Entrenamientos nuevos| coach["Coach local · Python"]
    hevy -->|Historial, rutinas y catálogo| coach
    web["Hevy Web · captura de pulso"] --> coach
    coach -->|Reporte validado y gráfica| worker
    coach -->|Notificación con enlace| gmail["Gmail"]
    gmail --> browser["Navegador · reporte React"]
    worker -->|Vista, JSON y gráfica privada| browser
```

1. Hevy avisa de un entrenamiento nuevo. El Worker guarda el evento en D1 antes de confirmar y consulta el detalle en segundo plano. Un cron recupera pendientes y reservas vencidas. [Flujo de recepción](diagrams/workout-ingestion.svg)
2. El coach local descarga los eventos procesados y completa el historial y el catálogo con Hevy. Python calcula las métricas. LangGraph valida el comentario de ChatGPT y puede producir el reporte determinista por sí solo.
3. El coach publica el reporte V8 y la gráfica disponible. D1 conserva los datos privados. El Worker devuelve un enlace firmado y el contenido de la notificación. El coach registra el estado antes de intentar el envío por Gmail para evitar duplicados.
4. El enlace abre la aplicación React. La página privada y la vista previa autónoma comparten las mismas secciones, el orbe y el contrato de datos. El iframe de frecuencia preserva la gráfica interactiva original.

## Límites de código

| Carpeta | Responsabilidad |
| --- | --- |
| [`fitness_agent/commands/`](../../fitness_agent/commands/) | Uso local. El CLI interpreta argumentos y deriva a sincronización, rutinas, coach, gimnasio o captura de pulso. |
| [`fitness_agent/coach/`](../../fitness_agent/coach/) | Métricas, interpretación validada, adaptación al contrato V8 y coordinación de publicación y correo. |
| [`cloudflare/src/`](../../cloudflare/src/) | Worker TypeScript. `worker.ts` enruta, `workouts.ts` recibe y recupera eventos, `reports.ts` publica y autoriza reportes, `charts.ts` sirve gráficas independientes. |
| [`shared/`](../../shared/) | Contrato V8, validación de entrada, notificación y tema de frecuencia usados por más de un entorno. |
| [`frontend/`](../../frontend/) | React y TypeScript. `src/` contiene las piezas del reporte, `web/` las entradas privada y autónoma, `gym/` las interfaces locales 3D y `tools/orb-editor/` el editor del orbe. |

## Rutinas y gimnasio

`sync` mantiene una copia local de B, D y E en `data/`. Las preferencias, rutinas exportadas, planos y respaldos se quedan en el equipo. `routine apply --confirm` es la única escritura a Hevy, con comparación de versión, respaldo y relectura.

`gym space` edita el inventario y el plano de casillas. React monta la interfaz y un controlador TypeScript gestiona Three.js, el canvas del plano y las interacciones de alta frecuencia. Python valida el formato persistido y guarda el inventario. `gym graph` calcula distancias, grupos y orden de ejercicios. `gym path` presenta el cálculo en 3D desde esa misma fuente. Las rutas del gimnasio se sirven en loopback y requieren el token de la sesión local para leer o grabar datos.

- [API pública e interna de Hevy](../integrations/hevy.md)
- [API del Worker y del gimnasio](../integrations/worker.md)
- [Operación y pruebas](../operations/runbook.md)
