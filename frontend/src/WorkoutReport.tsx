import { MuscleRadar } from './MuscleRadar';
import React, { useState, type ReactNode } from 'react';
import { type Report, type Exercise, type MaybeNumber, type HRWindow, type WorkoutTrend, type TrendRange, COLORS as C, finite, num, pct, tone, color, domain, gaugeDomain, muscleColor, muscleLabel, verdictTone } from './model';
import { MuscleDonut } from './MuscleDonut';
import { VERDICT_ICONS } from './verdictIcons';
import { LiquidOrb } from './LiquidOrb';
import './report.css';

const Logo = () => <div className="li-logo" aria-hidden="true"><svg viewBox="0 0 40 40" fill="currentColor"><rect x={4} y={24} width={9} height={12} rx={3}/><rect x={15.5} y={4} width={9} height={32} rx={3}/><rect x={27} y={15} width={9} height={21} rx={3}/></svg></div>;
const Kpi = ({label,value,unit,inlineUnit,cls=''}:{label:string;value:ReactNode;unit?:string;inlineUnit?:string;cls?:string}) => <div className="li-kpi"><small>{label}</small><strong className={cls}>{value}{inlineUnit&&value!=='N/A'&&<> <span className="li-kpi-inline-unit">{inlineUnit}</span></>}</strong>{unit&&<small>{unit}</small>}</div>;

function formatDuration(label: string) {
  if (!/^\d+:\d{2}$/.test(label)) return label;
  const minutes = Number(label.split(':')[0]);
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours}h ${minutes % 60}min` : `${minutes}min`;
}

const Analysis = ({text,label='AI Analysis'}:{text?:string;label?:string}) => text ? <div className="li-insight"><h3 className="li-insight-title">{label}</h3><p>{text}</p></div>:null;
const Section = ({title,children,headingClassName='li-eyebrow li-session-title'}:{title:string;children:ReactNode;headingClassName?:string}) => <section className="li-section"><h2 className={headingClassName}>{title}</h2>{children}</section>;

export function PerformanceGauge({value}:{value:MaybeNumber}) {
  if(!finite(value)) return <p className="li-caption">Insufficient comparable history.</p>;
  const d=gaugeDomain(value); const x=(v:number)=>175+v/d*160;
  const marker = x(value);
  const wideTicks = d >= 10_000;
  const ticks = wideTicks || !Number.isInteger(d/2) ? [-d, 0, d] : [-d,-d/2,0,d/2,d];
  return <svg className="li-svg li-performance-gauge" viewBox="0 0 350 54" role="img" aria-label={pct(value)}>
    <rect x="15" y="21" width="160" height="12" rx="4" fill="var(--ios-track)"/><rect x="175" y="21" width="160" height="12" rx="4" fill="var(--ios-track)"/><rect x={Math.min(175,marker)} y={21} width={Math.abs(marker-175)} height={12} rx={6} fill={color(value)}/>
    <line x1="175" x2="175" y1="19" y2="40" stroke="currentColor" opacity=".55" strokeDasharray="3 2"/>
    <circle cx={marker} cy="27" r="7" fill={color(value)} stroke="var(--li-gauge-outline, #fff)" strokeWidth="1.5"/>
    <text x={marker} y="13" textAnchor={marker < 55 ? 'start' : marker > 295 ? 'end' : 'middle'}
      className={tone(value)} fill="currentColor" fontSize="14" fontWeight="700">{pct(value)}</text>
    {ticks.map(v=><text key={v} x={x(v)} y="49" textAnchor={wideTicks && v !== 0 ? v < 0 ? 'start' : 'end' : 'middle'} fontSize="10" fill="var(--li-muted)">{v>0?'+':v<0?'−':''}{Math.abs(v)}%</text>)}
  </svg>;
}
export function MuscleHybrid({muscles}:{muscles:Report['muscles']}) {
  const [selectedName, setSelectedName] = useState<string | null>(null);
  const rows = muscles.filter(m => m.sets > 0);
  const total = rows.reduce((sum, m) => sum + m.sets, 0);
  const selected = rows.find(m => m.name === selectedName);
  const max = Math.max(1, ...rows.map(m => m.sets));
  const unit = Math.max(1, Math.ceil(max / 24));
  const blocks = Math.ceil(max / unit);
  const circumference = 2 * Math.PI * 58;
  if (!total) return <p className="li-caption">No classified working sets.</p>;

  const share = (sets: number) => `${num(100 * sets / total, 1)}%`;
  return <div className="li-hybrid">
    <svg className="li-svg" viewBox="0 0 150 170" aria-hidden="true">
      {rows.map((m, i) => {
        const length = m.sets / total * circumference;
        const gap = Math.min(4, length / 4);
        const offset = rows.slice(0, i).reduce((sum, row) => sum + row.sets, 0);
        return <circle key={m.name} className="li-muscle-segment" cx="75" cy="75" r="58" fill="none"
          stroke={muscleColor(m.name)} strokeWidth="18" strokeDasharray={`${length - gap} ${circumference}`}
          strokeDashoffset={-offset / total * circumference} transform="rotate(-90 75 75)"
          opacity={selected && selected !== m ? .4 : 1}
          onPointerEnter={event => { if (event.pointerType !== 'touch') setSelectedName(m.name); }}
          onPointerLeave={event => { if (event.pointerType !== 'touch') setSelectedName(null); }}
          onPointerUp={event => { if (event.pointerType === 'touch') setSelectedName(m.name); }}/>;
      })}
      <text x="75" y={selected ? 75 : 68} dominantBaseline="central" textAnchor="middle" fontSize={selected ? 27 : 40} fontWeight="700" fill="currentColor">
        {selected ? share(selected.sets) : total}
      </text>
      {selected ? null : <text x="75" y="98" textAnchor="middle" fontSize="12" fill="var(--li-muted)">Sets</text>}
      {selected ? <text x="75" y="159" textAnchor="middle" fontSize="10" fill="var(--li-muted)">
        {muscleLabel(selected.name)}
      </text> : null}
    </svg>
    <div>
      {rows.map(m => <button type="button" className="li-muscle-row" key={m.name}
        aria-label={`${muscleLabel(m.name)}, ${m.sets} sets, ${share(m.sets)}`}
        onPointerEnter={event => { if (event.pointerType !== 'touch') setSelectedName(m.name); }}
          onPointerLeave={event => { if (event.pointerType !== 'touch') setSelectedName(null); }}
        onFocus={() => setSelectedName(m.name)} onBlur={() => setSelectedName(null)}
        onClick={() => setSelectedName(m.name)}>
        <span className="li-muscle-label"><span>{muscleLabel(m.name)}</span><b>{m.sets}</b></span>
        <span className="li-blocks" aria-hidden="true">{Array.from({length: blocks}, (_, i) => {
          const filled = Math.min(1, Math.max(0, (m.sets - i * unit) / unit));
          return <span key={i} style={{background: filled === 1 ? muscleColor(m.name) : filled === 0
            ? 'var(--li-empty-block, #EDF0EF)'
            : `linear-gradient(to right, ${muscleColor(m.name)} ${filled * 100}%, var(--li-empty-block, #EDF0EF) ${filled * 100}%)`}}/>;
        })}</span>
      </button>)}
    </div>
    <span className="li-sr" role="status">{selected ? `${muscleLabel(selected.name)}: ${share(selected.sets)}` : `${total} sets`}</span>
  </div>;
}

export function CardiovascularRange({windows, average}: {windows: HRWindow[]; average: MaybeNumber}) {
  if (!windows.length) return null;
  const low=Math.floor(Math.min(...windows.map(w=>w.min),...(finite(average)?[average]:[]))/10)*10; const high=Math.max(low+10,Math.ceil(Math.max(...windows.map(w=>w.max),...(finite(average)?[average]:[]))/10)*10);const x=(n:number)=>111+(n-low)/(high-low)*222; const height=windows.length*42+44;
  const tickValues=Array.from({length:6},(_,i)=>low+(high-low)*i/5);
  return <div className="li-chart-section"><h3 className="li-eyebrow li-session-title">Cardiovascular demand by exercise</h3><svg className="li-svg" viewBox={`0 0 350 ${height}`} role="img" aria-label="Observed heart rate range and average by estimated exercise window">
    {tickValues.map(v=><g key={v}><line x1={x(v)} x2={x(v)} y1="8" y2={height-33} stroke="currentColor" opacity=".09"/><text x={x(v)} y={height-17} fontSize="9" textAnchor="middle" fill="var(--li-muted)">{Math.round(v)}</text></g>)}
    {finite(average)&&<line x1={x(average)} x2={x(average)} y1="8" y2={height-33} stroke={C.hr} strokeDasharray="3 2" opacity=".65"/>}
    {windows.map((w,i)=><g key={w.id}><title>{w.name}: {w.samples} samples; {num(w.mean,1)} BPM average</title><text x="0" y={29+i*42} fontSize="10" fill="currentColor">{w.name.length>20?w.name.slice(0,19)+'…':w.name}</text><line x1={x(w.min)} x2={x(w.max)} y1={25+i*42} y2={25+i*42} stroke="var(--ios-pink)" strokeWidth="8" opacity=".42" strokeLinecap="round"/><circle cx={x(w.mean)} cy={25+i*42} r="5.5" fill="var(--ios-pink)"/><text x={x(w.mean)} y={14+i*42} textAnchor="middle" fontSize="10" fontWeight="700" fill="currentColor">{num(w.mean,1)}</text>{w.max-w.min>(high-low)*.09?<g><text x={x(w.min)} y={39+i*42} fontSize="8" textAnchor="middle" fill="var(--li-muted)">{w.min}</text><text x={x(w.max)} y={39+i*42} fontSize="8" textAnchor="middle" fill="var(--li-muted)">{w.max}</text></g>:<text x={x(w.mean)} y={39+i*42} fontSize="8" textAnchor="middle" fill="var(--li-muted)">{w.min}–{w.max}</text>}</g>)}
    <text x="222" y={height-1} textAnchor="middle" fontSize="9" fill="var(--li-muted)">Heart rate (BPM)</text>
  </svg></div>;
}
function formatOrdinal(value: number): string {
  const lastTwo = value % 100;
  if (lastTwo >= 11 && lastTwo <= 13) return `${value}th`;
  switch (value % 10) { case 1: return `${value}st`; case 2: return `${value}nd`; case 3: return `${value}rd`; default: return `${value}th`; }
}
export function ExercisePosition({currentPosition, totalExercises, previousPosition}:{currentPosition?: number; totalExercises?: number; previousPosition?: number | null}) {
  if (!Number.isInteger(currentPosition) || !Number.isInteger(totalExercises) || totalExercises! < 1
      || currentPosition! < 1 || currentPosition! > totalExercises!) return null;
  return <div className="exercise-position">
    <span className="exercise-position-label">Exercise position</span>
    <strong className="exercise-position-value">{formatOrdinal(currentPosition!)}</strong>
    <div className="exercise-position-track" role="img" aria-label={`Exercise ${currentPosition} of ${totalExercises}`}>
      {Array.from({length: totalExercises!}, (_, index) => <span key={index} aria-hidden="true"
        className={index + 1 === currentPosition ? 'exercise-position-segment is-current' : 'exercise-position-segment'}/>)}
    </div>
    <span className="exercise-position-previous">{typeof previousPosition === 'number' && Number.isInteger(previousPosition) && previousPosition > 0
      ? `Previously ${formatOrdinal(previousPosition)}` : 'No previous comparison'}</span>
  </div>;
}
export function ExerciseCard({exercise:e,scale}:{exercise:Exercise;scale:number}) {
  const bar = (reps: MaybeNumber, load: string, fill: string, current = false) => (
    <div className={`li-barline ${current ? 'ios-set-current' : 'ios-set-previous'}`}>
      <span className="li-set-series">{current ? 'Now' : 'Prior'}</span>
      <span className="li-bar-load">{load}</span>
      <div className="li-bar-area" aria-hidden="true">
        {finite(reps) ? <span className="li-bar" style={{width: `${100 * reps / Math.max(1, scale)}%`, background: fill}}/> : null}
      </div>
      <span className="li-bar-value">{num(reps)}</span>
    </div>
  );
  return <article className="li-exercise">
    <div className="li-exhead">
      <div className="li-exidentity">
        <span className="li-ex-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.5">
            <path d="M3 10v4m3-7v10m12-10v10m3-7v4M6 12h12" strokeLinecap="round"/>
          </svg>
          {e.thumbnailUrl ? <img src={e.thumbnailUrl} alt="" loading="lazy" referrerPolicy="no-referrer"
            onError={event => { event.currentTarget.hidden = true; }}/> : null}
        </span>
        <div className="exercise-header">
          <div className="li-exname"><h3>{e.name}</h3><small>{muscleLabel(e.muscle)}</small></div>
          <ExercisePosition currentPosition={e.currentPosition} totalExercises={e.totalExercises} previousPosition={e.previousPosition}/>
        </div>
      </div>
      <div className="li-grid li-session-metrics li-ex-kpi">
        <Kpi label="Sets" value={num(e.workingSets)}/>
        <Kpi label="Reps" value={num(e.reps)}/>
        <Kpi label="Volume" value={num(e.volumeLbReps)} inlineUnit="lbs"/>
      </div>
    </div>
    <div className="li-sep"/>
    {e.sets.map(set => {
      const matched = set.comparison === 'matched' && finite(set.previousReps) && finite(set.currentReps);
      const hasPrevious = matched || (set.comparison === 'incompatible' && finite(set.previousReps));
      const previousLoad = matched ? set.loadLabel : set.previousLoadLabel ?? 'Load unavailable';
      const delta = matched ? set.currentReps! - set.previousReps! : 0;
      // Now: blue when reps went up, red when they went down, gray when equal or not comparable.
      const fill = delta > 0 ? C.accent : delta < 0 ? C.negative : C.neutral;
      return <div className="li-set-row" key={set.ordinal}>
        <h4 className="li-eyebrow">Set {set.ordinal}</h4>
        {hasPrevious ? bar(set.previousReps, previousLoad, C.neutral) : <div className="li-barline li-caption">No match</div>}
        {bar(set.currentReps, set.loadLabel, fill, true)}
      </div>;
    })}
    {e.records?.length ? <div className="li-insight"><strong>Verified personal records</strong><ul>{e.records.map((record, index) => <li key={index}>{record}</li>)}</ul></div> : null}
    <div className="li-insight">
      <h3 className="li-eyebrow li-session-title li-ex-analysis-title">
        Performance Analysis
        <span className={`li-ex-change ${tone(e.changePct)}`}>{pct(e.changePct)}</span>
      </h3>
      {e.analysis ? <p>{e.analysis}</p> : null}
    </div>
  </article>;
}
export function DivergingChart({exercises}:{exercises:Exercise[]}) {
  const d=domain(exercises.map(e=>e.changePct),30);
  const wideTicks = d >= 10_000;
  const center = wideTicks ? 191 : 201;
  const x = (v:number) => center + v / d * (wideTicks ? 66 : 92);
  const h=exercises.length*40+32;
  const ticks = wideTicks ? [-d, 0, d] : Array.from({length:7},(_,i)=>-d+i*d/3);
  return <svg className="li-svg" viewBox={`0 0 350 ${h}`} role="img" aria-label="Percentage change by exercise">{ticks.map(v=><g key={v}><line x1={x(v)} x2={x(v)} y1="8" y2={h-38} stroke="currentColor" opacity={v===0?.5:.09} strokeDasharray={v===0?'3 3':undefined}/><text x={x(v)} y={h-3} textAnchor="middle" fontSize="8" fill="var(--li-muted)">{v>0?'+':v<0?'−':''}{Math.round(Math.abs(v))}%</text></g>)}{exercises.map((e,i)=><g key={e.id}><title>{e.name}: {pct(e.changePct)}</title><text x="0" y={30+i*40} fontSize="10" fill="currentColor">{e.name.length>20?e.name.slice(0,19)+'…':e.name}</text>{finite(e.changePct)&&(e.changePct===0?<circle cx={center} cy={25+i*40} r="3.5" fill={C.neutral}/>:<rect x={Math.min(center,x(e.changePct))} y={17+i*40} width={Math.abs(x(e.changePct)-center)} height="16" rx="8" fill={color(e.changePct)}/>)}<text x="349" y={30+i*40} textAnchor="end" fontSize="10" fontWeight="700" fill="currentColor">{pct(e.changePct)}</text></g>)}</svg>;
}
const TREND_METRICS = [
  {key: 'volume', label: 'Volume', unit: 'lbs', value: (p: WorkoutTrend) => p.volumeLbReps},
  {key: 'reps', label: 'Reps', unit: 'reps', value: (p: WorkoutTrend) => p.reps},
  {key: 'duration', label: 'Duration', unit: 'min', value: (p: WorkoutTrend) => p.durationSeconds / 60},
] as const;
function niceTicks(lo: number, hi: number, count = 4) {
  if (hi === lo) { const pad = Math.max(1, Math.abs(hi) * .1); lo -= pad; hi += pad; }
  const raw = (hi - lo) / (count - 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => s >= raw) ?? 10 * mag;
  const start = Math.floor(lo / step) * step;
  const ticks: number[] = [];
  for (let t = start; t <= hi + step * .001; t += step) ticks.push(+t.toFixed(6));
  if (ticks[ticks.length - 1] < hi) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}
const compact = (n: number) => n >= 1000 ? `${num(n / 1000, n >= 10_000 ? 0 : 1)}k` : num(Math.round(n));
const TREND_RANGES: {key: TrendRange; label: string; short: string; days: number | null}[] = [
  {key: 'last3Months', label: 'Last 3 months', short: '3 months', days: 91},
  {key: 'last6Months', label: 'Last 6 months', short: '6 months', days: 182},
  {key: 'year', label: 'Year', short: 'Year', days: 365},
  {key: 'allTime', label: 'All time', short: 'All time', days: null},
];
function WorkoutTrends({trends, analysis}: {trends: WorkoutTrend[]; analysis?: Report['trendAnalysis']}) {
  if (!trends.length) return null;
  return <>{TREND_METRICS.map(m => <div className="li-trend-block" key={m.key}>
    <h3 className="li-eyebrow li-session-title">{m.label}</h3>
    <TrendCard trends={trends} initial={m.key} analysis={analysis?.[m.key]}/>
  </div>)}</>;
}
function TrendCard({trends: allTrends, initial, analysis}: {trends: WorkoutTrend[]; initial: typeof TREND_METRICS[number]['key']; analysis?: Partial<Record<TrendRange, string | null>>}) {
  const metricKey = initial;
  const [selected, setSelected] = useState<number | null>(null);
  const [rangeKey, setRangeKey] = useState<TrendRange>('year');
  if (!allTrends.length) return null;
  const range = TREND_RANGES.find(r => r.key === rangeKey)!;
  const latestTime = Date.parse(allTrends[allTrends.length - 1].date);
  const trends = allTrends.filter(p => range.days === null || (latestTime - Date.parse(p.date)) / 86_400_000 < range.days);
  const metric = TREND_METRICS.find(m => m.key === metricKey)!;
  const fmt = new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', timeZone: 'UTC'});
  const fmtYear = new Intl.DateTimeFormat('en-US', {month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC'});
  const points = trends.flatMap(p => { const v = metric.value(p); return finite(v) ? [{date: p.date, time: Date.parse(p.date), value: v}] : []; });
  const active = points[selected ?? points.length - 1] ?? points[points.length - 1];
  const W = 640, H = 240, L = 78, R = 10, T = 10, B = 210;
  const ticks = points.length ? niceTicks(Math.min(...points.map(p => p.value)), Math.max(...points.map(p => p.value))) : [];
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const n = points.length;
  const x = (i: number) => n === 1 ? (L + W - R) / 2 : L + (W - R - L) * i / (n - 1);
  const y = (v: number) => B - (B - T) * (v - lo) / (hi - lo);
  const activeIndex = active ? points.indexOf(active) : -1;
  const tickIndexes = n === 1 ? [0] : n <= 3 ? points.map((_, i) => i) : [...new Set(Array.from({length: 5}, (_, i) => Math.round(i * (n - 1) / 5)))];
  const pick = (event: React.PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const vx = (event.clientX - box.left) * W / box.width;
    const i = n === 1 ? 0 : Math.round((vx - L) / ((W - R - L) / (n - 1)));
    setSelected(Math.max(0, Math.min(n - 1, i)));
  };
  return <><div className="li-trend">
    <div className="li-trend-head">
      {active ? <><strong>{metric.key === 'volume' ? compact(active.value) : Math.round(active.value)}{metric.key === 'duration' ? 'min' : ` ${metric.unit}`}</strong>
        <span className="li-trend-date">{new Date(active.time).getUTCFullYear() === new Date(points[n - 1].time).getUTCFullYear() ? fmt.format(active.time) : fmtYear.format(active.time)}</span></> : <strong>N/A</strong>}
      <label className="li-trend-range">
        <span>{range.short}</span>
        <svg viewBox="0 0 12 8" aria-hidden="true"><path d="M1 1.5l5 5 5-5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"/></svg>
        <select value={rangeKey} aria-label={`${metric.label} time range`}
          onChange={event => { setRangeKey(event.target.value as TrendRange); setSelected(null); }}>
          {TREND_RANGES.map(r => <option key={r.key} value={r.key}>{r.label}</option>)}
        </select>
      </label>
    </div>
    {n ? <svg className="li-svg li-trend-plot" viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0}
      aria-label={`${metric.label} per workout: ${points.map(p => `${fmt.format(p.time)}, ${num(Math.round(p.value))} ${metric.unit}`).join('; ')}. Use arrow keys to explore.`}
      onPointerDown={pick} onPointerMove={pick}
      onPointerLeave={event => { if (event.pointerType === 'mouse') setSelected(null); }}
      onKeyDown={event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        event.preventDefault();
        setSelected(Math.max(0, Math.min(n - 1, activeIndex + (event.key === 'ArrowLeft' ? -1 : 1))));
      }}>
      {ticks.map(t => <g key={t}><line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--li-trend-grid)"/>
        <text x={0} y={y(t) + 4} textAnchor="start" fontSize="12" fill="var(--li-trend-muted)">{Math.round(t)} {metric.unit}</text></g>)}
      <line x1={L} x2={L} y1={T} y2={B} stroke="var(--li-trend-axis)"/><line x1={L} x2={W - R} y1={B} y2={B} stroke="var(--li-trend-axis)"/>
      {tickIndexes.map(i => <text key={i} x={x(i)} y={B + 20} fontSize="12" fill="var(--li-trend-muted)" textAnchor={n > 1 && i === n - 1 ? 'end' : 'middle'}>{fmt.format(points[i].time)}</text>)}
      {selected !== null && active ? <line x1={x(activeIndex)} x2={x(activeIndex)} y1={T} y2={B} stroke="currentColor" strokeOpacity=".4" strokeWidth="2.5"/> : null}
      <polyline points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} fill="none" stroke="currentColor" strokeWidth="3" strokeLinejoin="round"/>
      {points.map((p, i) => <circle key={p.date + i} cx={x(i)} cy={y(p.value)} r="5" fill="currentColor"/>)}
      {selected !== null && active ? <g pointerEvents="none">
        <circle cx={x(activeIndex)} cy={y(active.value)} r="11" fill="currentColor" fillOpacity=".3"/>
        <circle cx={x(activeIndex)} cy={y(active.value)} r="6" fill="currentColor"/>
      </g> : null}
    </svg> : <small className="li-caption">No recorded {metric.label.toLowerCase()} values.</small>}
  </div>
  <Analysis label={`${metric.label} Analysis`} text={analysis?.[rangeKey] ?? undefined}/>
  </>;
}
const VerdictIcon = ({name}: {name?: string}) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
  dangerouslySetInnerHTML={{__html: VERDICT_ICONS[name ?? ''] ?? VERDICT_ICONS['check-circle']}}/>;
export function FinalVerdict({report: r}: {report: Report}) {
  const conclusions = r.verdictConclusions?.length ? r.verdictConclusions : [{text: r.verdict!}];
  return <section className="li-section li-verdict-section" aria-labelledby="li-verdict-title"><div className="li-verdict-panel">
    <header className="li-verdict-header">
      <div className="li-verdict-orb"><LiquidOrb fallback={<svg viewBox="0 0 64 64" aria-hidden="true">
        <defs><radialGradient id="li-verdict-orb" cx=".42" cy=".38" r=".7"><stop offset="0" stopColor="#d5ecf3"/><stop offset=".45" stopColor="#3c8fd4"/><stop offset=".8" stopColor="#1b2f73"/><stop offset="1" stopColor="#e6b5ef"/></radialGradient></defs>
        <circle cx="32" cy="32" r="24" fill="url(#li-verdict-orb)"/><circle cx="32" cy="32" r="23.6" fill="none" stroke="#fff" strokeOpacity=".5" strokeWidth=".8"/></svg>}/></div>
      <h2 id="li-verdict-title">Coach’s Final Verdict</h2>
    </header>
    <div className="li-verdict-cards">{conclusions.map((item, i) => <article className="li-card li-verdict-card" key={i}>
      <span className={`li-verdict-icon li-verdict-tone-${verdictTone(item.icon)}`}><VerdictIcon name={item.icon}/></span>
      {item.title ? <h3>{item.title.replace(/\.\s*$/, '')}</h3> : null}
      <p>{item.text}</p>
    </article>)}</div>
    <footer className="li-verdict-closing">
      <p className="li-verdict-motto">Pursue excellence<br/><span>Progress with evidence</span></p>
      <small>Your personal AI Performance Coach</small>
    </footer>
  </div></section>;
}
export function WorkoutReport({report:r,originalHeartRateChart,headerAction}:{report:Report;originalHeartRateChart?:ReactNode;headerAction?:ReactNode}) {
  const scale=Math.max(1,...r.exercises.flatMap(e=>e.sets.flatMap(s=>[s.previousReps,s.currentReps]).filter(finite)));
  const p=r.performance; const highlight=r.exercises.find(e=>e.id===r.executive.highlightId);const counts=[{label:'Improved',n:p.improved,c:C.positive,cls:'up'},{label:'Maintained',n:p.maintained,c:C.neutral,cls:''},{label:'Regressed',n:p.lower,c:C.negative,cls:'down'}];
  return <main className="li-report"><header className="li-header"><Logo/><div className="li-grow"><b>LIFT INTELLIGENCE</b><small>SCIENCE-BASED BODYBUILDING</small></div>{headerAction}</header>
    <section className="li-overview"><div className="li-workout-heading"><h1>{r.title}</h1><small>{r.dateLabel.split(' · ')[0]}</small></div><article className="li-performance-panel"><h2 className="li-card-heading">Performance Change</h2>{finite(p.changePct)&&<div className={`li-performance-value ${tone(p.changePct)}`}>{pct(p.changePct)}</div>}<PerformanceGauge value={p.changePct}/><small className="li-caption">{p.referenceLabel}</small></article>
      <article className="li-workload-panel"><h2 className="li-card-heading">Training workload</h2>
      <div className="li-grid li-session-metrics">
        <Kpi label="Time" value={formatDuration(r.durationLabel)}/>
        <Kpi label="Volume" value={num(r.volumeLbReps)} inlineUnit="lbs"/>
        <Kpi label="Sets" value={num(r.workingSets)}/>
      </div></article>
    </section>
    <Section title="Executive Intelligence" headingClassName="li-eyebrow li-session-title li-executive-title"><article className="li-executive-panel"><div className="li-grid li-executive-counts">{counts.map(k=><Kpi key={k.label} label={k.label} value={k.n} cls={k.cls}/>)}</div><div className="li-segment" aria-hidden="true">{counts.flatMap(k=>Array.from({length:k.n},(_,i)=><i key={`${k.label}-${i}`} style={{background:k.c}}/>))}{Array.from({length:Math.max(0,r.exerciseCount-p.eligible)},(_,i)=><i key={`unmatched-${i}`} style={{background:C.unmatched}}/>)}</div>{p.eligible<r.exerciseCount&&<small>{r.exerciseCount-p.eligible} not comparable</small>}</article>
      {highlight && (r.executive.highlightText || finite(highlight.changePct)) ? (
        <div className="li-highlight">
          <div className="li-highlight-label">Performance highlight</div>
          <div className="li-row">
            <h3>{highlight.name}</h3>
            {finite(highlight.changePct) ? <strong className={`li-pct ${tone(highlight.changePct)}`}>{pct(highlight.changePct)}</strong> : null}
          </div>
          {r.executive.highlightText ? <small className="li-caption">{r.executive.highlightText}</small> : null}
        </div>
      ) : null}
    </Section>
    <section className="li-section li-muscle-section" aria-labelledby="li-muscle-distribution"><h2 id="li-muscle-distribution" className="muscle-distribution-title">Primary Muscle Distribution</h2><MuscleDonut muscles={r.muscles}/><Analysis label="Workload Analysis" text={r.muscleAnalysis}/>{r.muscleRadar&&<MuscleRadar data={r.muscleRadar}/>}</section>
    {r.cardio&&<Section title="Workout heart rate" headingClassName="li-eyebrow li-session-title"><div className="li-protected-chart">{r.cardio.originalChartAvailable&&originalHeartRateChart!=null?originalHeartRateChart:<div className="li-black-slot"><b>Original black heart rate chart</b><small>{originalHeartRateChart === null ? 'The original chart is unavailable for this workout.' : 'Original component not connected in this preview. No substitute chart is rendered.'}</small></div>}</div>
      <CardiovascularRange windows={r.cardio.windows} average={r.cardio.average}/>
      <Analysis label="Cardiovascular Analysis" text={r.cardio.analysis}/>
    </Section>}
    <Section title="Exercise Intelligence">{r.exercises.map(e=><ExerciseCard key={e.id} exercise={e} scale={scale}/>)}</Section>
    {(r.progression || r.workoutTrends?.length) ? <section className="li-section">
      <h2 className="li-editorial-heading">Progressive overload</h2>
      {r.progression ? <article className="li-overload-panel"><DivergingChart exercises={r.exercises}/></article> : null}
      <Analysis label="Progressive Overload Analysis" text={r.progression?.analysis}/>
      {r.workoutTrends ? <WorkoutTrends trends={r.workoutTrends} analysis={r.trendAnalysis}/> : null}
    </section> : null}
    {r.verdict&&<FinalVerdict report={r}/>}
  </main>;
}
