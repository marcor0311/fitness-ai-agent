import { createRoot } from 'react-dom/client';
import { useGymScene } from '../use-gym-scene';
import { MachineCatalog, PendingMachines, type CatalogView } from './catalog-panel';
import './surface.css';

const loadScene = () => import('./scene').then(module => module.mountEditor);

function SpaceApp() {
  const { error, view } = useGymScene<CatalogView>(loadScene);
  return <>
    <header>
      <h1>Espacio del gimnasio</h1>
      <select id="gym-select" aria-label="Gimnasio"></select>
      <button id="add-gym" title="Agregar otro gimnasio">+ Gimnasio</button>
      <input id="gym-name" aria-label="Nombre del gimnasio" style={{ width: 170 }} />
      <span className="spacer"></span>
      <span id="status" role="status">Cargando…</span>
      <button id="save" className="primary" disabled>Guardar</button>
    </header>
    <main>
      <aside className="left">
        <h2>Máquinas de Hevy</h2>
        <input id="search" className="search" type="search" placeholder="Buscar máquina o ejercicio (p. ej. leg press, triceps)" />
        <div id="pending">{view ? <PendingMachines machines={view.pending} /> : null}</div>
        <div id="palette">{view ? <MachineCatalog categories={view.categories} /> : null}</div>
      </aside>
      <section id="view">
        <div className="toolbar">
          <span className="group">
            <button data-mode="machines" className="active" title="Ubicar y mover máquinas">Máquinas</button>
            <button data-mode="shape" title="Pintar las salas y poner las puertas">Plano: salas y puertas</button>
          </span>
          <span className="sep"></span>
          <span className="group">
            <button id="undo" title="Deshacer (⌘/Ctrl+Z)" disabled>↶</button>
            <button id="redo" title="Rehacer (⇧⌘/Ctrl+Shift+Z)" disabled>↷</button>
          </span>
          <span className="sep"></span>
          <span id="machine-tools" className="group">
            <button id="rotate" title="Girar 90° (R); Shift+R gira 15°">Girar 90°</button>
          </span>
          <span id="shape-tools" className="group" hidden>
            <button data-zone="Máquinas" className="active" title="Arrastrá para dibujar el área de máquinas">Máquinas</button>
            <button data-zone="Recepción" title="Arrastrá para dibujar la recepción (con paredes y puerta)">Recepción</button>
            <button data-tool="erase" title="Arrastrá para quitar: huecos, columnas, rincones">Borrar</button>
            <button data-tool="door" title="Tocá una pared para poner o quitar una puerta">Puerta</button>
          </span>
          <span id="view-tools" className="group">
            <span className="sep"></span>
            <button id="top-view">Vista superior</button>
            <button id="frame">Encuadrar</button>
            <label><input type="checkbox" id="snap" defaultChecked /> Ajuste 0,1 m</label>
            <label><input type="checkbox" id="labels" defaultChecked /> Nombres</label>
          </span>
        </div>
        <canvas id="plan" hidden></canvas>
        <div className="hint" id="hint"></div>
        <div id="fallback" role="alert" hidden={!error}><p>{error}</p></div>
      </section>
      <aside className="right">
        <div id="machine-panel">
          <h2>Máquina seleccionada</h2>
          <div id="selected"><p className="muted">Seleccioná una máquina en el plano o agregala desde la lista.</p></div>
          <h2>En el plano</h2>
          <ul id="placed" className="placed"></ul>
        </div>
        <div id="shape-panel" hidden></div>
      </aside>
    </main>
  </>;
}

createRoot(document.getElementById('app')!).render(<SpaceApp />);
