import { useEffect, useState } from 'react';
import { type Muscle, muscleLabel } from './model';

/** Annotated donut for primary muscle distribution. Geometry follows the reference design exactly. */
/** Reference shades, used as-is for workouts with five muscles or fewer. */
const COLORS = ['#0065D1', '#007AFF', '#559CF0', '#8EB7E9', '#ADB7C7'];

/**
 * One distinct blue per segment for any count. Beyond the reference five, shades are spread
 * evenly from dark to light and interleaved (dark, light, dark, ...) so neighbours, including
 * the last and first segments around the ring, never share or nearly share a colour.
 */
export function donutColors(count: number): string[] {
  if (count <= COLORS.length) return COLORS.slice(0, count);
  const shades = Array.from({ length: count }, (_, i) => {
    const t = i / (count - 1);
    return `hsl(${212 - 4 * t} ${Math.round(100 - 62 * t)}% ${Math.round(26 + 56 * t)}%)`;
  });
  const half = Math.ceil(count / 2);
  return Array.from({ length: count }, (_, i) => shades[i % 2 ? half + (i >> 1) : i >> 1]);
}
const CX = 180, CY = 142, R = 75, CIRC = 2 * Math.PI * R, GAP = 5;
const VIEW_H = 285;

type Anchor = 'start' | 'end';
type Label = { line: string; x: number; y: number; anchor: Anchor };

/** Reference coordinates for the five-segment 3/3/2/2/2 workout. */
const REFERENCE: Label[] = [
  { line: '245,77 264,53 350,53', x: 350, y: 32, anchor: 'end' },
  { line: '245,207 264,232 350,232', x: 350, y: 248, anchor: 'end' },
  { line: '136,221 122,249 20,249', x: 20, y: 265, anchor: 'start' },
  { line: '88,142 75,142 10,142', x: 10, y: 121, anchor: 'start' },
  { line: '136,63 120,39 10,39', x: 10, y: 18, anchor: 'start' },
];
const REFERENCE_SETS = [3, 3, 2, 2, 2];

/** Elbow connectors from each segment midpoint; labels sit above the horizontal run, de-collided per side. */
function computeLabels(fractions: number[]): Label[] {
  let acc = 0;
  const items = fractions.map((f, i) => {
    const mid = (acc + f / 2) * 2 * Math.PI - Math.PI / 2; acc += f;
    const cos = Math.cos(mid), sin = Math.sin(mid);
    return { i, right: cos >= 0, sx: CX + 92 * cos, sy: CY + 92 * sin, ex: CX + 122 * cos, ey: CY + 122 * sin };
  });
  const out: Label[] = new Array(fractions.length);
  const MIN_Y = 39, MAX_Y = 249, SPACING = 40;
  for (const right of [true, false]) {
    const side = items.filter(it => it.right === right).sort((a, b) => a.ey - b.ey);
    const ys = side.map(it => Math.min(MAX_Y, Math.max(MIN_Y, it.ey)));
    for (let k = 1; k < ys.length; k++) ys[k] = Math.max(ys[k], ys[k - 1] + SPACING);
    if (ys.length && ys[ys.length - 1] > MAX_Y) {
      ys[ys.length - 1] = MAX_Y;
      for (let k = ys.length - 2; k >= 0; k--) ys[k] = Math.min(ys[k], ys[k + 1] - SPACING);
    }
    side.forEach((it, k) => {
      const y = ys[k], endX = right ? 350 : 10;
      const elbowX = right ? Math.max(it.ex, it.sx + 8) : Math.min(it.ex, it.sx - 8);
      out[it.i] = { line: `${it.sx.toFixed(1)},${it.sy.toFixed(1)} ${elbowX.toFixed(1)},${y.toFixed(1)} ${endX},${y.toFixed(1)}`, x: endX, y: y - 21, anchor: right ? 'end' : 'start' };
    });
  }
  return out;
}

export function MuscleDonut({ muscles }: { muscles: Muscle[] }) {
  const [selected, setSelected] = useState<number | null>(null);
  useEffect(() => setSelected(null), [muscles]);

  const total = muscles.reduce((s, m) => s + Math.max(0, m.sets || 0), 0);
  if (!total) return <p className="muscle-empty">No muscle distribution data available.</p>;

  const trained = muscles.filter(m => m.sets > 0);
  const colors = donutColors(trained.length);
  const parts = trained.map((m, i) => ({
    name: muscleLabel(m.name), sets: m.sets,
    color: colors[i], percentage: m.sets / total * 100,
  }));
  const untrained = muscles.filter(m => !(m.sets > 0)).map(m => muscleLabel(m.name));
  const isReference = parts.length === REFERENCE_SETS.length && parts.every((p, i) => p.sets * 12 === REFERENCE_SETS[i] * total);
  const labels = isReference ? REFERENCE : computeLabels(parts.map(p => p.sets / total));
  const toggle = (i: number) => setSelected(prev => prev === i ? null : i);
  const active = selected !== null ? parts[selected] : null;

  let before = 0;
  return <div className="muscle-distribution">
    <svg viewBox={`0 0 360 ${VIEW_H}`} className="muscle-distribution-chart" role="group" aria-label="Primary muscle distribution">
      {parts.map((part, i) => {
        const length = part.sets / total * CIRC;
        // Small segments shrink the gap so they never disappear or read larger than they are.
        const gap = parts.length === 1 ? 0 : Math.min(GAP, length * 0.4);
        const dash = Math.max(0.01, length - gap);
        const offset = -(before / total) * CIRC - gap / 2;
        before += part.sets;
        const isSel = selected === i;
        return <circle key={part.name} cx={CX} cy={CY} r={R} fill="none" stroke={part.color}
          strokeWidth={isSel ? 37 : 31} strokeDasharray={`${dash} ${CIRC - dash}`} strokeDashoffset={offset}
          transform={`rotate(-90 ${CX} ${CY})`} strokeLinecap={length < 24 ? 'butt' : 'round'}
          opacity={selected === null || isSel ? 1 : 0.25} className="muscle-donut-segment"
          role="button" tabIndex={0} aria-pressed={isSel}
          aria-label={`${part.name}, ${part.sets} sets, ${part.percentage.toFixed(1)} percent`}
          onClick={() => toggle(i)}
          onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(i); } }}/>;
      })}
      <text x={180} y={130} fontSize={54} fontWeight={700} textAnchor="middle" dominantBaseline="central" fill="currentColor" letterSpacing={-2} dx={-1} pointerEvents="none">{active ? active.sets : total}</text>
      <text x={180} y={170} fontSize={13} textAnchor="middle" fill="currentColor" opacity={0.55} pointerEvents="none">sets</text>
      {active && <text x={180} y={187} fontSize={11} textAnchor="middle" fill="currentColor" pointerEvents="none">{active.name}</text>}
      {parts.map((part, i) => {
        const pos = labels[i];
        return <g key={`annotation-${part.name}`} opacity={selected === null || selected === i ? 1 : 0.45} className="muscle-annotation" onClick={() => toggle(i)}>
          <polyline points={pos.line} fill="none" stroke={part.color} strokeWidth={1.2}/>
          <text x={pos.x} y={pos.y} fontSize={11} fontWeight={500} textAnchor={pos.anchor} fill="currentColor">{part.name}</text>
          <text x={pos.x} y={pos.y + 17} fontSize={15} fontWeight={650} textAnchor={pos.anchor} fill="currentColor">{part.percentage.toFixed(1)}%</text>
        </g>;
      })}
    </svg>
    <p className="muscle-distribution-caption">Select a muscle to explore its distribution</p>
    {untrained.length ? <p className="muscle-distribution-caption">0 sets: {untrained.join(', ')}</p> : null}
  </div>;
}
