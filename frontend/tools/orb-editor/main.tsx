import { useEffect, useRef, useState, type CSSProperties } from 'react';
import { createRoot } from 'react-dom/client';
import { createLiquidOrb, ORB_DEFAULTS, ORB_MOTION, ORB_PALETTES, type OrbHandle, type OrbParams } from '../../src/orbRenderer';
import './editor.css';

const STORE = 'lift-intelligence:orb-editor:v3';
type NumKey = Exclude<keyof OrbParams, 'colors'>;
const COLOR_NAMES = ['Profundo', 'Cuerpo', 'Luz', 'Acento cálido'];
const SLIDERS: { key: NumKey; label: string; min: number; max: number; step: number; group: string }[] = [
  { key: 'coreOffset', label: 'Core offset', min: 0, max: 0.8, step: 0.01, group: 'Look' },
  { key: 'crescentReach', label: 'Crescent reach', min: 0.2, max: 1.4, step: 0.01, group: 'Look' },
  { key: 'crescentWidth', label: 'Crescent width', min: 0.04, max: 0.6, step: 0.005, group: 'Look' },
  { key: 'speed', label: 'Speed', min: 0, max: 1.5, step: 0.01, group: 'Motion' },
  { key: 'sway', label: 'Sway', min: 0, max: 4, step: 0.05, group: 'Motion' },
  { key: 'spin', label: 'Spin', min: -2, max: 2, step: 0.05, group: 'Motion' },
  { key: 'flow', label: 'Flow', min: 0.3, max: 3, step: 0.05, group: 'Motion' },
  { key: 'lightDrift', label: 'Light drift', min: 0, max: 3, step: 0.01, group: 'Motion' },
  { key: 'pulse', label: 'Pulse', min: 0, max: 2, step: 0.01, group: 'Motion' },
  { key: 'size', label: 'Size', min: 0.6, max: 1.2, step: 0.01, group: 'Shape' },
  { key: 'warmLight', label: 'Warm light', min: 0, max: 1.5, step: 0.01, group: 'Light' },
  { key: 'rim', label: 'Rim', min: 0, max: 1, step: 0.01, group: 'Light' },
  { key: 'exposure', label: 'Exposure', min: 0.4, max: 1.4, step: 0.01, group: 'Light' },
  { key: 'grain', label: 'Grain', min: 0, max: 0.5, step: 0.005, group: 'Light' },
];

function loadParams(): OrbParams {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE) ?? 'null');
    if (!Array.isArray(saved?.colors) || saved.colors.length !== 4 ||
        !saved.colors.every((color: unknown) => typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color))) {
      return ORB_DEFAULTS;
    }
    const params = { ...ORB_DEFAULTS, colors: saved.colors };
    for (const { key, min, max } of SLIDERS) {
      const value = saved[key];
      if (typeof value === 'number' && Number.isFinite(value)) params[key] = Math.max(min, Math.min(value, max));
    }
    return params;
  } catch {
    return ORB_DEFAULTS;
  }
}

const swatch = (c: OrbParams['colors']) =>
  `radial-gradient(circle at 38% 34%, ${c[2]}, ${c[1]} 45%, ${c[0]} 80%, ${c[3]})`;

function Sliders({ group, params, onChange }: {
  group: string;
  params: OrbParams;
  onChange: (key: NumKey, value: number) => void;
}) {
  return SLIDERS.filter(item => item.group === group).map(({ key, label, min, max, step }) => (
    <div className="oe-slider" key={key}>
      <label htmlFor={key}>{label}</label>
      <output htmlFor={key}>{params[key].toFixed(step < 0.01 ? 3 : 2)}</output>
      <input type="range" id={key} min={min} max={max} step={step} value={params[key]}
        style={{ '--p': `${(params[key] - min) / (max - min) * 100}%` } as CSSProperties}
        onChange={event => onChange(key, event.currentTarget.valueAsNumber)} />
    </div>
  ));
}

function OrbEditor() {
  const [params, setParams] = useState(loadParams);
  const [dark, setDark] = useState(true);
  const [paused, setPaused] = useState(false);
  const [showColors, setShowColors] = useState(false);
  const [available, setAvailable] = useState(true);
  const [copyLabel, setCopyLabel] = useState('Copiar ajustes');
  const large = useRef<HTMLDivElement>(null);
  const mini = useRef<HTMLDivElement>(null);
  const output = useRef<HTMLPreElement>(null);
  const handles = useRef<OrbHandle[]>([]);
  const copyTimeout = useRef<number>(undefined);
  const json = JSON.stringify(params, null, 2)
    .replace(/\[\s+("#\w+"),\s+("#\w+"),\s+("#\w+"),\s+("#\w+")\s+\]/, '[$1, $2, $3, $4]');

  useEffect(() => {
    const full = createLiquidOrb(large.current!, { dprCap: 2, dark: true });
    const small = createLiquidOrb(mini.current!, { dprCap: 2, dark: true });
    handles.current = [full, small].filter((orb): orb is OrbHandle => orb !== null);
    setAvailable(full !== null);
    return () => {
      handles.current.forEach(orb => orb.destroy());
      handles.current = [];
      window.clearTimeout(copyTimeout.current);
    };
  }, []);

  useEffect(() => {
    handles.current.forEach(orb => orb.set(params));
    try { localStorage.setItem(STORE, JSON.stringify(params)); } catch { /* Storage is optional. */ }
  }, [params]);

  useEffect(() => { handles.current.forEach(orb => orb.setDark(dark)); }, [dark]);
  useEffect(() => { handles.current.forEach(orb => orb.setPaused(paused)); }, [paused]);

  function update(next: Partial<OrbParams>) {
    setParams(current => ({ ...current, ...next }));
  }

  function setColor(index: number, value: string) {
    setParams(current => {
      const colors: OrbParams['colors'] = [...current.colors];
      colors[index] = value;
      return { ...current, colors };
    });
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(json);
      setCopyLabel('Copiado');
    } catch {
      if (output.current) getSelection()?.selectAllChildren(output.current);
      setCopyLabel('Seleccionado, copiá con ⌘C');
    }
    window.clearTimeout(copyTimeout.current);
    copyTimeout.current = window.setTimeout(() => setCopyLabel('Copiar ajustes'), 1800);
  }

  return <div className="oe" style={{ '--accent': params.colors[1] } as CSSProperties}>
    <section className={dark ? 'oe-stage' : 'oe-stage is-light'}>
      <div className="oe-orb" ref={large} role="img" aria-label="Vista previa del orbe">
        {available ? null : 'Este navegador no tiene WebGL.'}
      </div>
      <div className="oe-stage-bar">
        <div className="oe-mini"><div className="oe-mini-orb" ref={mini} />
          <div><b>Tamaño real</b><small>Como aparece en el veredicto</small></div>
        </div>
        <div className="oe-seg" role="group" aria-label="Fondo">
          <button type="button" aria-pressed={dark} onClick={() => setDark(true)}>Oscuro</button>
          <button type="button" aria-pressed={!dark} onClick={() => setDark(false)}>Claro</button>
        </div>
      </div>
    </section>
    <aside className="oe-panel">
      <h1>Orb</h1>
      <p>Ajustá el orbe del veredicto. Los cambios se ven en vivo y se guardan en este navegador.</p>
      <section className="oe-group"><h2>Look</h2>
        <Sliders group="Look" params={params} onChange={(key, value) => update({ [key]: value })} />
      </section>
      <section className="oe-group"><h2>Palette</h2>
        <div className="oe-palettes">
          {Object.entries(ORB_PALETTES).map(([name, colors]) => (
            <button type="button" className="oe-palette" key={name}
              aria-pressed={colors.every((color, index) => color === params.colors[index])}
              onClick={() => update({ colors })}><i style={{ background: swatch(colors) }} />{name}</button>
          ))}
        </div>
        <label className="oe-toggle"><span>Edit colours</span><input type="checkbox" checked={showColors}
          onChange={event => setShowColors(event.currentTarget.checked)} /></label>
        <div className="oe-colors" hidden={!showColors}>
          {params.colors.map((color, index) => (
            <label className="oe-color" key={COLOR_NAMES[index]}>
              <input type="color" value={color} onChange={event => setColor(index, event.currentTarget.value)} />
              <span><b>{COLOR_NAMES[index]}</b><code>{color}</code></span>
            </label>
          ))}
        </div>
      </section>
      <section className="oe-group"><h2>Motion</h2>
        <div className="oe-seg oe-motion" role="group" aria-label="Motion preset">
          {Object.entries(ORB_MOTION).map(([name, preset]) => (
            <button type="button" key={name}
              aria-pressed={Object.entries(preset).every(([key, value]) => params[key as NumKey] === value)}
              onClick={() => update(preset)}>{name}</button>
          ))}
        </div>
        <label className="oe-toggle"><span>Paused</span><input type="checkbox" checked={paused}
          onChange={event => setPaused(event.currentTarget.checked)} /></label>
        <Sliders group="Motion" params={params} onChange={(key, value) => update({ [key]: value })} />
      </section>
      {['Shape', 'Light'].map(group => (
        <section className="oe-group" key={group}><h2>{group}</h2>
          <Sliders group={group} params={params} onChange={(key, value) => update({ [key]: value })} />
        </section>
      ))}
      <div className="oe-actions"><button type="button" onClick={() => setParams(ORB_DEFAULTS)}>Reset</button>
        <button type="button" className="primary" onClick={() => void copy()}>{copyLabel}</button></div>
      <div className="oe-out"><small>Pegá esto en frontend/src/orb-params.json</small><pre ref={output}>{json}</pre></div>
    </aside>
  </div>;
}

createRoot(document.getElementById('orb-editor')!).render(<OrbEditor />);
