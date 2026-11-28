# Frontend

React, TypeScript y Vite para Lift Intelligence V8, el editor de orbe y el gimnasio local. Three.js se instala con las dependencias, en la misma versión usada por el editor y el visor originales.

Desde la raíz, con Node.js 22.18 o posterior:

```sh
npm ci --prefix frontend
npm --prefix frontend run typecheck
npm --prefix frontend test
npm --prefix frontend run build:report
npm --prefix frontend run build:gym
```

| Superficie | Fuente | Cómo usarla |
| --- | --- | --- |
| Reporte privado | `src/` y `web/main.tsx` | El build `build:report` genera los archivos estáticos que sirve el Worker. El JSON viene de la ruta privada autorizada. |
| Vista previa autónoma | `web/local.tsx` y `build-local.mjs` | `.venv/bin/python -m fitness_agent coach preview` o `coach run --dry-run`. Usan la misma presentación del Worker. |
| Muestra de desarrollo | `index.html` y `src/fixture.json` | `npm --prefix frontend run dev`. La muestra es sintética y queda fuera del build privado. |
| Editor y grafo 3D | `gym/space/` y `gym/path/` | `python3 -m fitness_agent gym space` y `gym path`. Los builds se sirven en loopback desde el CLI. |
| Editor de orbe | `tools/orb-editor/` | En desarrollo, abrir `/orb-editor.html` con Vite. `npm --prefix frontend run orb-editor` genera HTML autónomo. |

La referencia local de B‑Lower es `data/coach/previews/b-lower-v8.html`. Para comparar una compilación nueva, elegí una ruta distinta con `coach preview --fixture b-lower --out <ruta>`.

El editor de orbe guarda los ajustes en el navegador. Para que una configuración se use en futuros reportes, copiá el JSON a `src/orb-params.json` y recompilá el frontend. El shader en `src/orbRenderer.ts` se comparte con el orbe del veredicto.

[Arquitectura general](../docs/architecture/overview.md) · [Contrato V8](../shared/report.ts) · [Diseño](../DESIGN.md)
