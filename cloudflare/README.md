# Worker de entrenamientos y reportes

El Worker usa Cloudflare Workers y D1. Recibe el webhook personal de Hevy, guarda el evento antes de responder y consulta el detalle en segundo plano. El cron recupera eventos pendientes y reservas vencidas. También publica el reporte React que abre el enlace de Gmail. El agente genera el análisis y envía el correo por Gmail. Su entorno de ejecución está por definir.

- [API del Worker](../docs/integrations/worker.md)
- [Hevy pública e interna](../docs/integrations/hevy.md)
- [Arquitectura](../docs/architecture/overview.md)

## Desarrollo local

Desde la raíz, instalá los dos paquetes con Node.js 22.18 o posterior.

```sh
npm ci --prefix frontend
npm ci --prefix cloudflare
npm --prefix cloudflare run typecheck
npm --prefix cloudflare test
```

Desde `cloudflare/`, copiá `dev.vars.example` a `.dev.vars` y usá secretos propios de desarrollo. Podés dejar `HEVY_API_KEY` vacía para probar la recepción sin consultar Hevy. Usá HTTPS local para poder abrir los reportes firmados.

```sh
npm run db:local
npm run dev -- --local-protocol https
```

Las pruebas usan SQLite en memoria y respuestas simuladas de Hevy. Verifican recepción durable, recuperación de eventos, paginación, gráficas privadas y el flujo de publicación, enlace, sesión y lectura del reporte. Para validar el empaquetado sin desplegar, corré `npm run build:report` y luego `npx wrangler deploy --dry-run`.

## Configuración de una instalación

Reutilizá la base D1 configurada en `wrangler.jsonc` si pertenece al Worker que estás actualizando. Para una instalación nueva, creá la base con `wrangler d1 create fitness-hevy` y configurá el ID y la cuenta correspondientes.

| Secreto del Worker | Valor |
| --- | --- |
| `HEVY_API_KEY` | Clave personal de Hevy Pro. |
| `HEVY_WEBHOOK_AUTH` | Encabezado `Authorization` completo de la suscripción personal de Hevy. |
| `READ_API_AUTH` | Encabezado `Authorization` independiente para el consumidor local. |
| `CHART_UPLOAD_AUTH` | Encabezado `Authorization` independiente para publicar gráficas y reportes. |
| `REPORT_SIGNING_KEY` | Secreto aleatorio independiente de al menos 32 caracteres. |

Configurá los secretos con `npx wrangler secret put <NOMBRE>` o en Cloudflare. El coach local necesita los encabezados de lectura y publicación, en el archivo `.env` de la raíz o por variables de entorno. `CLOUD_API_URL` selecciona el Worker. La clave de firma queda en Cloudflare.

Para una publicación aprobada, aplicá las migraciones pendientes con `npm run db:remote` y desplegá con `npm run deploy`. Conservá los archivos de migración ya aplicados. En la configuración de desarrollador de Hevy, suscribí la URL HTTPS del Worker terminada en `/webhooks/hevy` con `HEVY_WEBHOOK_AUTH`. Verificá `/health` y el flujo de recepción desde el [runbook](../docs/operations/runbook.md).

[Workers Free](https://developers.cloudflare.com/workers/platform/limits/) · [Cuotas de D1](https://developers.cloudflare.com/d1/platform/pricing/) · [Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/)
