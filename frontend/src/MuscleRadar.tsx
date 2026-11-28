import { useState } from 'react';
import { muscleLabel, type MuscleRadarData, type WorkloadPeriodId, type WorkloadTotals } from './model';

const periodLabels: Record<WorkloadPeriodId, string> = {
  '30d': '30 days', '3m': '3 months', '1y': '1 year', all: 'All time',
};
const rings = Array.from({ length: 8 }, (_, index) => (index + 1) / 8);
const CX = 175, CY = 116, R = 80;

const duration = (seconds: number) => {
  const minutes = Math.round(seconds / 60), hours = Math.floor(minutes / 60);
  return hours ? `${hours}h ${minutes % 60}min` : `${minutes}min`;
};
const compact = (value: number) => value >= 1e6 ? `${+(value / 1e6).toFixed(value >= 1e7 ? 0 : 1)} million`
  : value >= 1e3 ? `${Math.round(value / 1e3)}k` : `${Math.round(value)}`;
const cards: { label: string; get: (t: WorkloadTotals) => number; show: (n: number) => string }[] = [
  { label: 'Workouts', get: t => t.workouts, show: n => n.toLocaleString('en-US') },
  { label: 'Duration', get: t => t.durationSeconds, show: duration },
  { label: 'Volume', get: t => t.volumeLbReps, show: n => `${compact(n)} lbs` },
  { label: 'Sets', get: t => t.sets, show: n => n.toLocaleString('en-US') },
];

export function MuscleRadar({ data }: { data: MuscleRadarData }) {
  const [selection, setSelection] = useState<WorkloadPeriodId>('30d');
  const period = data.periods.find(item => item.id === selection) ?? data.periods[0];
  const { current, previous } = period;
  const size = data.axes.length;
  const maximum = Math.max(1, ...current.muscles, ...(previous?.muscles ?? []));
  const point = (index: number, radius: number) => {
    const angle = index * Math.PI * 2 / size - Math.PI / 2 - Math.PI / size;
    return [CX + Math.cos(angle) * radius, CY + Math.sin(angle) * radius] as const;
  };
  const polygon = (values: number[]) =>
    values.map((value, index) => point(index, value / maximum * R).join(',')).join(' ');

  return <div className="li-muscle-radar">
    <h2 className="li-card-heading li-radar-title">Muscle workload vs history</h2>
    <div className="li-radar-periods" role="group" aria-label="Period">
      {data.periods.map(item => <button key={item.id} type="button" aria-pressed={selection === item.id}
        onClick={() => setSelection(item.id)}>{periodLabels[item.id]}</button>)}
    </div>
    <svg viewBox="0 0 350 232" className="li-svg" role="img"
      aria-label={data.axes.map((name, index) => `${muscleLabel(name)}: ${current.muscles[index]} sets`
        + (previous ? `, previous ${previous.muscles[index]}` : '')).join('. ')}>
      {rings.map(ring => <polygon key={ring} className="li-radar-grid"
        points={polygon(data.axes.map(() => ring * maximum))}/>)}
      {data.axes.map((name, index) => {
        const [x, y] = point(index, R);
        const [labelX, labelY] = point(index, R + 14);
        return <g key={name}>
          <line className="li-radar-spoke" x1={CX} y1={CY} x2={x} y2={y}/>
          <text className="li-radar-label" x={labelX} y={labelY} dy=".35em"
            textAnchor={Math.abs(labelX - CX) < 30 ? 'middle' : labelX > CX ? 'start' : 'end'} fontSize="11">
            {muscleLabel(name)}</text>
        </g>;
      })}
      {previous && <polygon className="li-radar-history" points={polygon(previous.muscles)}/>}
      <polygon className="li-radar-current" points={polygon(current.muscles)}/>
    </svg>
    <div className="li-radar-legend" aria-hidden="true">
      <span className="li-radar-key-current">Current</span>
      {previous && <span className="li-radar-key-history">Previous</span>}
    </div>
    <div className="li-radar-cards">
      {cards.map(card => {
        const now = card.get(current), before = previous ? card.get(previous) : null;
        const delta = before === null ? null : now - before;
        return <div key={card.label} className="li-radar-stat">
          <small>{card.label}</small>
          <strong>{card.show(now)}</strong>
          {delta !== null && delta !== 0 && <span className={delta > 0 ? 'up' : 'down'}>
            {delta > 0 ? '↑' : '↓'} {card.show(Math.abs(delta))}</span>}
        </div>;
      })}
    </div>
    {period.insight ? <div className="li-insight li-radar-analysis"><h3 className="li-insight-title">Workload Analysis</h3><p aria-live="polite">{period.insight}</p></div> : null}
  </div>;
}
