// Builds the liquid orb editor into one self-contained HTML file.
// Usage: node build-orb-editor.mjs [output path] (default: dist/orb-editor.html)
import { mkdir, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'vite';

const here = fileURLToPath(new URL('.', import.meta.url));
const out = resolve(process.argv[2] ?? resolve(here, 'dist/orb-editor.html'));
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  root: here,
  build: {
    write: false,
    lib: { entry: resolve(here, 'tools/orb-editor/main.tsx'), name: 'OrbEditor', formats: ['iife'] },
  },
});
const { output } = Array.isArray(bundle) ? bundle[0] : bundle;
const script = output.find(file => file.type === 'chunk' && file.isEntry).code.replace(/<\/script/gi, '<\\/script');
const css = output.find(file => file.type === 'asset' && file.fileName.endsWith('.css')).source;
await mkdir(dirname(out), { recursive: true });
await writeFile(out, `<!doctype html>
<html lang="es"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Liquid Orb Editor</title><style>${css}</style></head>
<body><div id="orb-editor"></div><script>${script}</script></body></html>
`);
console.log(out);
