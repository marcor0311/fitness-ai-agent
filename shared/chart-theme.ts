// Embedded presentation overrides for the original chart’s ID-scoped styles.
const themeLayer = `<style>
/* The chart and its summary are two report cards on the report's page tone. */
html:not([data-report-theme="light"]), html:not([data-report-theme="light"]) body { background: #1c1c1e; }
html:not([data-report-theme="light"]) body > section {
  --bar: #48484a !important;
  --bar-on: #8e8e93 !important;
  --surface: #2c2c2e;
  background: #1c1c1e !important;
}
html:not([data-report-theme="light"]) body > section .card { border-color: #48484a !important; }
body > section > h2.nav { display: none !important; }
body > section .head {
  padding: 16px 16px 0 !important;
  border-radius: 22px 22px 0 0;
  background: var(--surface);
}
body > section .chart {
  margin-top: 0 !important;
  padding: 20px 0 8px;
  border-radius: 0 0 22px 22px;
  background: var(--surface);
}
body > section .band {
  height: 12px !important;
  margin: 0 !important;
  background: transparent !important;
}
body > section .summary {
  padding: 22px 16px 16px !important;
  border-radius: 22px;
  background: var(--surface);
}
body > section .summary > h3 { visibility: hidden; }
body > section .summary > dl { margin-top: 6px !important; }
body > section { padding-bottom: 2px !important; }
body > section .rule {
  height: 322px !important;
  background: repeating-linear-gradient(to top, #48484a 0 3px, transparent 3px 7px) !important;
}
body > section .ticks span {
  font-size: 9px !important;
  line-height: 10px;
  white-space: nowrap;
}
body > section .icons button {
  top: 278px !important;
  width: 32px !important;
  height: 32px !important;
  box-shadow: 0 0 0 2px #2c2c2e;
  z-index: 1;
}
html[data-report-theme="light"] body > section .icons button {
  box-shadow: 0 0 0 2px #fff;
}
html[data-report-theme="light"], html[data-report-theme="light"] body {
  background: #f5f5f7;
  color-scheme: light;
}
html[data-report-theme="light"] body > section {
  --muted: #5c6169 !important;
  --edge: #b4bac2 !important;
  --bar: #cdd1d7 !important;
  --bar-on: #7a4550 !important;
  --band: #f1f2f4 !important;
  --surface: #fff;
  background: #f5f5f7 !important;
  color: #17211d !important;
  color-scheme: light !important;
}
html[data-report-theme="light"] body > section .reading span { color: var(--muted) !important; }
html[data-report-theme="light"] body > section .rule {
  background: repeating-linear-gradient(to top, #a6adb6 0 3px, transparent 3px 7px) !important;
}
html[data-report-theme="light"] body > section .cursor { background: #262b32 !important; }
html[data-report-theme="light"] body > section .dot {
  background: #b8323b !important;
  box-shadow: 0 0 0 6px #b8323b3d !important;
}
html[data-report-theme="light"] body > section .card { border-color: #d4d7dc !important; }
html[data-report-theme="light"] body > section :is(.plot, .icons button):focus-visible {
  outline-color: #9d2e37 !important;
}
</style>
<style>
/* Open Health-style layout: one surface, gradient trace, plain summary figures. */
html, body { background: #101012 !important; }
html[data-report-theme="light"], html[data-report-theme="light"] body { background: #f5f5f7 !important; }
body > section {
  --hr-accent: #ff375f !important; --hr-text: #ff6483 !important;
  --muted: #a6a6ae !important; --edge: #343438 !important; --bar: #343438 !important; --bar-on: #ff375f !important;
  --surface: transparent !important; background: #101012 !important; color: #f5f5f7 !important; padding-bottom: 0 !important;
}
html[data-report-theme="light"] body > section {
  --hr-accent: #ff2d55 !important; --hr-text: #c91c43 !important;
  --muted: #65656c !important; --edge: #dcdce1 !important; --bar: #dcdce1 !important; --bar-on: #ff2d55 !important;
  --surface: transparent !important; background: #f5f5f7 !important; color: #1d1d1f !important;
}
body > section .head { padding: 0 0 4px !important; background: transparent !important; border-radius: 0 !important; }
body > section .chart { padding: 16px 0 0 !important; background: transparent !important; border-radius: 0 !important; }
body > section .band { height: 6px !important; }
body > section .summary { background: transparent !important; border: 0 !important; border-top: 1px solid var(--edge) !important; border-radius: 0 !important; padding: 20px 0 0 !important; }
body > section .summary > dl { margin-top: 16px !important; gap: 20px 12px; }
body > section .summary .card, html[data-report-theme="light"] body > section .summary .card { background: transparent !important; border: 0 !important; border-radius: 0 !important; min-height: 0; padding: 0 !important; }
body > section .summary dt { font-size: 13px; color: var(--muted); }
body > section .summary dd { font-size: 28px; letter-spacing: -.04em; }
body > section .summary .card:nth-child(n) dd, html[data-report-theme="light"] body > section .summary .card:nth-child(n) dd { color: var(--hr-text) !important; }
body > section .summary .card:nth-child(2) dd svg { display: none; }
body > section .reading strong { font-size: 32px; letter-spacing: -.045em; color: var(--hr-text) !important; }
body > section .rule { opacity: .55; }
body > section .edge { opacity: .35; }
body > section .cursor { width: 1px; background: var(--muted) !important; }
body > section .dot, html[data-report-theme="light"] body > section .dot { background: var(--hr-accent) !important; box-shadow: none !important; }
body > section .plot [data-trace] { stroke: var(--hr-accent) !important; }
body > section .plot stop { stop-color: var(--hr-accent) !important; }
body > section .plot:focus-visible, body > section .icons button:focus-visible,
html[data-report-theme="light"] body > section :is(.plot, .icons button):focus-visible { outline-color: var(--hr-accent) !important; }
</style>
<script>
const summaryHeading = document.querySelector('body > section .summary > h3');
function reportSummaryPosition() {
  if (window.parent === window || !summaryHeading) return;
  const targetOrigin = location.protocol === 'about:' ? '*' : location.origin;
  const section = summaryHeading.closest('section');
  window.parent.postMessage({
    type: 'lift-intelligence:summary-position',
    top: summaryHeading.getBoundingClientRect().top + window.scrollY,
    height: Math.ceil(section.getBoundingClientRect().bottom + window.scrollY),
  }, targetOrigin);
}
if (summaryHeading) {
  new ResizeObserver(reportSummaryPosition).observe(summaryHeading.closest('section'));
}
window.addEventListener('message', event => {
  // A file-based report and its srcdoc iframe use opaque origins.
  const parentOrigin = location.protocol === 'about:' ? 'null' : location.origin;
  if (window.parent === window || event.source !== window.parent || event.origin !== parentOrigin) return;
  if (event.data?.type === 'lift-intelligence:theme' && ['light', 'dark'].includes(event.data.theme)) {
    document.documentElement.dataset.reportTheme = event.data.theme;
    reportSummaryPosition();
  }
});
</script>`;

// Saved heart rate charts use Spanish labels outside the English workout report.
const reportChartLabels = [
  ['<html lang="es">', '<html lang="en">'],
  ['aria-label="Frecuencia cardíaca del entrenamiento"', 'aria-label="Workout heart rate"'],
  ['<title>Frecuencia cardíaca · ', '<title>Heart rate · '],
  ['>Frecuencia cardíaca</h2>', '>Heart rate</h2>'],
  ['aria-label="Instante del entrenamiento"', 'aria-label="Workout time"'],
  ['<dt>Promedio bpm</dt>', '<dt>Average BPM</dt>'],
  ['<dt>Calorías</dt>', '<dt>Calories</dt>'],
  ['<dt>Mín. bpm</dt>', '<dt>Min. BPM</dt>'],
  ['<dt>Máx. bpm</dt>', '<dt>Max. BPM</dt>'],
  ['<h3>Resumen</h3>', '<h3>Heart rate summary</h3>'],
  ["'Ir a ' + exercise.title", "'Jump to ' + exercise.title"],
  ["'en el minuto ' + minute", "'at minute ' + minute"],
  ["' bpm en el minuto ' + minute", "' bpm at minute ' + minute"],
];

export function themedChart(html: string) {
  for (const [label, translation] of reportChartLabels) html = html.replace(label, translation);
  html = html
    .replace('const {duration, samples, exercises, summary} = model;',
      `const {samples, summary} = model;
    const lastSample = samples.at(-1)[0];
    const duration = Math.max(1, lastSample);
    const exercises = model.exercises
        .filter(exercise => exercise.start < lastSample)
        .map(exercise => ({...exercise, end: Math.min(exercise.end, lastSample)}));`)
    .replace('width = Math.max(available - RIGHT_PAD, duration / 60 * PER_MINUTE);',
      'width = Math.max(1, available - 30);')
    .replace("get('canvas').style.width = width + RIGHT_PAD + 'px';",
      "get('canvas').style.width = available + 'px';")
    .replace("get('ticks').replaceChildren(...ticks);", `get('ticks').replaceChildren(...ticks);
        const labels = ticks.map(tick => {
            const left = parseFloat(tick.style.left) + 3;
            return {tick, left, right: left + tick.getBoundingClientRect().width};
        });
        const lastLabel = labels.at(-1);
        let previousRight = -3;
        labels.forEach(label => {
            const {tick, left, right} = label;
            if (label !== lastLabel && (left < previousRight + 3 || right + 3 > lastLabel.left)) {
                tick.hidden = true;
                return;
            }
            tick.style.marginLeft = '0';
            tick.style.left = left + 'px';
            previousRight = right;
        });`)
    .replace('<path data-area fill="#ea5a50"></path>',
      '<defs><linearGradient id="hr-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-opacity=".30"/>' +
      '<stop offset="1" stop-opacity=".025"/></linearGradient></defs><path data-area fill="url(#hr-fill)"></path>' +
      '<path data-trace fill="none" stroke-width="2.2" stroke-linejoin="round" stroke-linecap="round"/>')
    .replace("get('area').setAttribute(", "get('trace').setAttribute('d', 'M' + points.join(' L'));\n        get('area').setAttribute(");
  const end = html.lastIndexOf('</body>');
  return end < 0 ? html + themeLayer : html.slice(0, end) + themeLayer + html.slice(end);
}
