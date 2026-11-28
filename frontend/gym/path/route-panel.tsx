import { useEffect, useRef, type CSSProperties } from 'react';
import type { PathState, Route, SeparatedPair } from '../api';

export type Mode = 'current' | 'proposal' | 'compare';
type Gym = PathState['gyms'][number];
type LoadedView = {
  kind: 'loaded';
  gym: Gym;
  plan?: Gym['routines'][number];
  order: Route | null;
  mode: Mode;
  activeIndex: number;
  busyLabels: PathState['busy_labels'];
  palette: string[];
  stepColors: string[];
  selectStep: (index: number) => void;
  focusPair: (pair: SeparatedPair) => void;
  highlightStation: (id: string | null) => void;
};
export type RouteView = LoadedView | { kind: 'error'; message: string };

export const meters = (value: number) => `${value.toFixed(1).replace('.', ',')} m`;
const busyColors: Record<number, string> = { 0: '#34d399', 1: '#facc15', 2: '#fb923c', 3: '#f43f5e' };
export const unknownBusyColor = '#64748b';
export const busyColor = (busy: number | null) => busy === null ? unknownBusyColor : busyColors[busy];

function RouteStats({ current, proposal }: { current: Route; proposal: Route | null }) {
  const saved = proposal ? current.walk_m - proposal.walk_m : 0;
  const pct = current.walk_m ? Math.round(saved / current.walk_m * 100) : 0;
  return <>
    <div className="stats">
      <div className="stat"><div className="k">Orden actual</div><div className="v">{meters(current.walk_m)}</div></div>
      {proposal ? <>
        <div className="stat">
          <div className="k">Propuesta</div><div className="v">{meters(proposal.walk_m)}</div>
          <div className={saved < -0.05 ? 'd more' : 'd'}>
            {saved > 0.05 ? `−${meters(saved)} (−${pct} %)` : saved < -0.05 ? `+${meters(-saved)} caminando` : 'igual distancia'}
          </div>
        </div>
        <div className="stat wide"><span className="k">Bloques que cambian de lugar</span><b>{proposal.moved}</b></div>
      </> : null}
    </div>
    {proposal && saved < 0.05 ? <p className="note">
      La propuesta camina igual o más: adelanta máquinas que suelen estar ocupadas.
    </p> : null}
  </>;
}

function Steps({ view, order }: { view: LoadedView; order: Route }) {
  const { activeIndex, busyLabels, mode, plan, palette, selectStep, stepColors } = view;
  const active = useRef<HTMLLIElement>(null);
  useEffect(() => {
    active.current?.scrollIntoView({ block: 'nearest' });
  }, [activeIndex]);
  const previousPositions = new Map<string, number>();
  if (mode === 'compare' && plan?.proposal) {
    plan.current?.steps.forEach((step, index) => {
      if (!previousPositions.has(step.exercise_template_id)) previousPositions.set(step.exercise_template_id, index + 1);
    });
  }

  return <>
    <h2>{mode === 'current' || !plan?.proposal ? 'Pasos · orden actual' : 'Pasos · propuesta'}</h2>
    <ol className="steps">
      {order.steps.map((step, index) => {
        const old = previousPositions.get(step.exercise_template_id);
        const superserie = index > 0 && order.steps[index - 1].block === step.block;
        const className = [superserie ? 'linked' : '', index === activeIndex ? 'active' : ''].filter(Boolean).join(' ');
        return <li key={`${step.exercise_template_id}-${index}`} className={className}
          ref={index === activeIndex ? active : null} onClick={() => selectStep(index)}>
          <span className="num" style={{ '--c1': stepColors[index], '--c2': palette[1] } as CSSProperties}>{index + 1}</span>
          <div style={{ minWidth: 0 }}>
            <div className="step-title" title={step.title ?? undefined}>{step.title}</div>
            <div className="step-sub">
              <span className="dot" style={{ background: busyColor(step.busy) }} />
              {step.station !== step.title ? step.station : step.busy === null ? 'sin dato de ocupación' : busyLabels[step.busy]}
              {superserie ? <span className="tag">superserie</span> : null}
              {old && old !== index + 1 ? <span className={`tag ${old > index + 1 ? 'up' : 'down'}`}>antes {old}</span> : null}
            </div>
          </div>
          <span className="leg">{index === 0 ? 'inicio' : `+${meters(step.leg_m)}`}</span>
        </li>;
      })}
    </ol>
  </>;
}

function GraphSummary({ view }: { view: LoadedView }) {
  const { graph, busy_unknown, separated } = view.gym;
  const names = graph.names;
  const groups = graph.clusters.filter(cluster => cluster.length > 1);
  const alone = graph.clusters.filter(cluster => cluster.length === 1).map(([id]) => names[id]);
  return <>
    <h2>Grafo de cercanía</h2>
    <p className="small" style={{ margin: 0 }}>
      {graph.placed.length} de {Object.keys(names).length} estaciones ubicadas · {graph.edges.length} uniones a {meters(graph.near_meters)} o menos
      {graph.walking ? ' caminando por la forma del gimnasio.' : ' en línea recta.'}
    </p>
    {groups.length ? <p className="small muted">{groups.length} grupo(s) de máquinas cercanas.</p> : null}
    {alone.length ? <p className="small muted">Aisladas: {alone.join(', ')}.</p> : null}
    {graph.unplaced.length ? <p className="small muted">Sin ubicar: {graph.unplaced.map(id => names[id]).join(', ')}.</p> : null}
    {graph.outside.length ? <p className="small" style={{ color: 'var(--warn)' }}>Fuera del contorno: {graph.outside.map(id => names[id]).join(', ')}.</p> : null}
    {busy_unknown.length ? <p className="small muted">{busy_unknown.length} sin dato de ocupación (se tratan como libres).</p> : null}
    {separated.length ? <>
      <h2>Al lado, pero separadas por pared</h2>
      <p className="small muted" style={{ margin: 0 }}>
        Cerca en línea recta, lejos caminando: no cuentan como cercanas ni para el orden propuesto.
      </p>
      <ul className="pairs">
        {separated.map(pair => (
          <li key={`${pair.a}:${pair.b}`} onClick={() => view.focusPair(pair)}
            onMouseEnter={() => view.highlightStation(pair.a)} onMouseLeave={() => view.highlightStation(null)}>
            {names[pair.a]} ↔ {names[pair.b]}{' '}
            <span className="m">{meters(pair.straight_m)} → {pair.walking_m === null ? 'sin camino' : meters(pair.walking_m)}</span>
          </li>
        ))}
      </ul>
    </> : null}
    <p className="small muted" style={{ marginTop: 18 }}>
      La propuesta considera metros caminados, ocupación y cercanía al orden actual. Para aplicarla, usá routine export y routine apply.
    </p>
  </>;
}

export function RoutePanel({ view }: { view?: RouteView }) {
  if (!view) return <p className="muted">Cargando…</p>;
  if (view.kind === 'error') return <p className="note warn">{view.message}</p>;
  const { gym, plan, order } = view;
  return <>
    {!gym.outline && gym.graph.placed.length ? <div className="callout">
      <b>Sin paredes dibujadas. </b>
      Las distancias son en línea recta. Dibujá contorno, paredes y puertas en gym space, guardá y tocá Recargar.
    </div> : null}
    {plan ? <>
      <h2>{plan.title}</h2>
      {plan.current ? <RouteStats current={plan.current} proposal={plan.proposal} /> : null}
      {plan.note ? <p className={plan.current ? 'note' : 'note warn'}>{plan.note}</p> : null}
      {plan.missing.length ? <>
        <p className="note warn">Falta ubicar en gym space:</p>
        <ul className="plain small">{plan.missing.map((item, index) => <li key={index}>{item}</li>)}</ul>
      </> : null}
      {order ? <Steps view={view} order={order} /> : null}
    </> : <p className="muted">No hay rutinas en data/snapshot.json.</p>}
    <GraphSummary view={view} />
  </>;
}
