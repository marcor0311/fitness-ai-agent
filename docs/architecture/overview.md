# Arquitectura

## Entrenamientos y reportes

```mermaid
flowchart LR
    hevy["Hevy · API pública"] -->|Aviso y detalle| worker["Cloudflare Worker · TypeScript"]
    worker <--> d1[("D1 · eventos, entrenamientos y reportes")]
    publisher["Cliente de publicación"] -->|Reporte validado y gráfica| worker
    worker -->|Vista, JSON y gráfica privada| browser["Navegador · reporte React"]
```

1. Hevy avisa de un entrenamiento nuevo. El Worker guarda el evento en D1 antes de confirmar y consulta el detalle en segundo plano. Un cron recupera pendientes y reservas vencidas. [Flujo de recepción](diagrams/workout-ingestion.svg)
2. El CLI Python descarga los entrenamientos procesados y genera el reporte calculado en Markdown y JSON.
3. El endpoint de publicación valida el reporte V8 y guarda sus datos y la gráfica disponible en D1. El Worker devuelve un enlace firmado y el contenido de la notificación.
4. El enlace abre la aplicación React. La página privada y la vista previa autónoma comparten las mismas secciones, el orbe y el contrato de datos. El iframe de frecuencia preserva la gráfica interactiva original.

## Límites de código

| Carpeta | Responsabilidad |
| --- | --- |
| [`fitness_agent/commands/`](../../fitness_agent/commands/) | Uso local. El CLI interpreta argumentos y deriva a sincronización, rutinas y gimnasio. |
| [`cloudflare/src/`](../../cloudflare/src/) | Worker TypeScript. `worker.ts` enruta, `workouts.ts` recibe y recupera eventos, `reports.ts` publica y autoriza reportes, `charts.ts` sirve gráficas independientes. |
| [`shared/`](../../shared/) | Contrato V8, validación de entrada, notificación y tema de frecuencia usados por más de un entorno. |
| [`frontend/`](../../frontend/) | React y TypeScript. `src/` contiene las piezas del reporte, `web/` las entradas privada y autónoma, `gym/` las interfaces locales 3D y `tools/orb-editor/` el editor del orbe. |

## Rutinas y gimnasio

`sync` mantiene una copia local de B, D y E en `data/`. Las preferencias, rutinas exportadas, planos y respaldos se quedan en el equipo. `routine apply --confirm` es la única escritura a Hevy, con comparación de versión, respaldo y relectura.

`gym space` edita el inventario y el plano de casillas. React monta la interfaz y un controlador TypeScript gestiona Three.js, el canvas del plano y las interacciones de alta frecuencia. Python valida el formato persistido y guarda el inventario. `gym graph` calcula distancias, grupos y orden de ejercicios. `gym path` presenta el cálculo en 3D desde esa misma fuente. Las rutas del gimnasio se sirven en loopback y requieren el token de la sesión local para leer o grabar datos.

- [API pública de Hevy](../integrations/hevy.md)
- [API del Worker y del gimnasio](../integrations/worker.md)
- [Operación y pruebas](../operations/runbook.md)
