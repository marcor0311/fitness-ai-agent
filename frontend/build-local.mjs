import { fileURLToPath } from 'node:url';
import { build } from 'vite';
import { themedChart } from '../shared/chart-theme.ts';

let input = '';
process.stdin.setEncoding('utf8');
for await (const chunk of process.stdin) input += chunk;
const { report, chart } = JSON.parse(input);
if (report.cardio) report.cardio.originalChartAvailable = Boolean(chart);
const payload = JSON.stringify({ report, chartHtml: chart ? themedChart(chart) : undefined }).replace(/</g, '\\u003c');
const bundle = await build({
  configFile: false,
  logLevel: 'error',
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  root: fileURLToPath(new URL('.', import.meta.url)),
  build: {
    write: false,
    lib: {
      entry: fileURLToPath(new URL('./web/local.tsx', import.meta.url)),
      name: 'LiftIntelligence',
      formats: ['iife'],
    },
  },
});
const { output } = Array.isArray(bundle) ? bundle[0] : bundle;
const script = output.find(file => file.type === 'chunk' && file.isEntry).code.replace(/<\/script/gi, '<\\/script');
const css = output.find(file => file.type === 'asset' && file.fileName.endsWith('.css')).source;

process.stdout.write(`<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer">
<title>Lift Intelligence V8</title><style>${css}</style></head>
<body><div id="root"></div><script id="report-data" type="application/json">${payload}</script>
<script>${script}</script></body></html>
`);
