import { createRoot } from 'react-dom/client';
import { useGymScene } from '../use-gym-scene';
import { RoutePanel, type RouteView } from './route-panel';
import './surface.css';

const loadScene = () => import('./scene').then(module => module.mountViewer);

function PathApp() {
  const { error, view } = useGymScene<RouteView>(loadScene);
  return <>
    <header>
      <h1>Recorrido del gimnasio</h1>
      <select id="gym-select" aria-label="Gimnasio"></select>
      <div id="routines" className="seg" role="tablist" aria-label="Rutina"></div>
      <div id="mode" className="seg" aria-label="Orden">
        <button data-mode="current">Actual</button>
        <button data-mode="proposal">Propuesta</button>
        <button data-mode="compare">Comparar</button>
      </div>
      <span className="spacer"></span>
      <span id="status" role="status">Cargando…</span>
      <button id="reload" title="Volver a leer data/gyms.json (por ejemplo, después de guardar en gym space)">Recargar</button>
    </header>
    <main>
      <section id="view">
        <div className="glass toolbar">
          <button id="top-view">Vista superior</button>
          <button id="frame">Encuadrar</button>
          <label><input type="checkbox" id="follow" defaultChecked /> Seguir</label>
          <label><input type="checkbox" id="show-graph" defaultChecked /> Grafo</label>
          <label><input type="checkbox" id="show-names" /> Nombres</label>
        </div>
        <div className="glass legend" id="legend"></div>
        <div className="glass player">
          <button id="prev" title="Paso anterior (←)" aria-label="Paso anterior">◀</button>
          <button id="play" title="Recorrer (espacio)">▶ Recorrer</button>
          <button id="next" title="Paso siguiente (→)" aria-label="Paso siguiente">▶</button>
          <select id="speed" defaultValue="1" aria-label="Velocidad">
            <option value="0.5">0,5×</option><option value="1">1×</option><option value="2">2×</option><option value="4">4×</option>
          </select>
          <span className="readout" id="readout"></span>
        </div>
        <div className="glass" id="empty"></div>
        <div id="fallback" role="alert" hidden={!error}><p>{error}</p></div>
      </section>
      <aside id="panel"><RoutePanel view={view} /></aside>
    </main>
  </>;
}

createRoot(document.getElementById('app')!).render(<PathApp />);
