import type { MaybeNumber } from "../../shared/report";
export type { Exercise, HRWindow, MaybeNumber, Muscle, MuscleRadarData, Report, SetRow, TrendRange, WorkoutTrend, WorkloadPeriodId, WorkloadTotals } from "../../shared/report";

export const COLORS = { positive:'var(--li-positive-mark)',negative:'var(--li-negative-mark)',neutral:'var(--li-history)',unmatched:'var(--li-accent)',brand:'var(--li-brand)',accent:'var(--li-accent)',hr:'var(--li-health)',purple:'var(--ios-purple)' };
const muscleColors: Record<string,string> = {quadriceps:'var(--ios-blue)',adductors:'var(--ios-orange)',hamstrings:'var(--ios-teal)',glutes:'var(--ios-purple)',lower_back:'var(--ios-indigo)',chest:'var(--ios-pink)',back:'var(--ios-cyan)',shoulders:'var(--ios-yellow)',biceps:'var(--ios-green)',triceps:'var(--ios-indigo)',calves:'var(--ios-mint)',abdominals:'var(--ios-orange)',forearms:'var(--ios-purple)',traps:'var(--ios-gray)'};
export const muscleColor = (name:string) => muscleColors[name.toLowerCase().replace(/\s+/g,'_')] ?? '#8999A3';
export const muscleLabel = (name:string) => name.replace(/_/g,' ').replace(/^./,s=>s.toUpperCase());
export const finite = (x:unknown): x is number => typeof x==='number' && Number.isFinite(x);
export const num = (n:MaybeNumber, digits=0) => finite(n) ? n.toLocaleString('en-US',{minimumFractionDigits:digits,maximumFractionDigits:digits}) : 'N/A';
export const pct = (n:MaybeNumber) => !finite(n) ? 'N/A' : Math.abs(n)<0.05 ? '0.0%' : `${n>0?'+':'−'}${Math.abs(n).toFixed(1)}%`;
export const tone = (n:MaybeNumber) => !finite(n)||n===0?'even':n>0?'up':'down';
export const color = (n:MaybeNumber) => !finite(n)||n===0?COLORS.neutral:n>0?COLORS.positive:COLORS.negative;
/** Symmetric, adaptive domain; never clip a signed percentage. */
/**
 * Performance gauge scale — "progress principle" (Amabile & Kramer): small wins only motivate when
 * they are *seen*, so the axis zooms to the change instead of a fixed ±20%.
 * - Gains aim to fill ~75% of their half-track, so a small gain is clearly visible.
 * - Losses fill ~50% (loss aversion: a drop feels ~2× a gain, so it is shown visibly but not alarmingly).
 * The scale moves in whole 5% steps (minimum ±5%), and the tick labels always show the true scale, so the zoom stays honest.
 */
export const gaugeDomain = (value:number) => {
  const target = Math.abs(value) / (value >= 0 ? 0.75 : 0.5);
  return Math.max(5, Math.ceil(target / 5 - 1e-9) * 5); // whole 5% steps: ±5, ±10, ±15…
};
export const domain = (values:MaybeNumber[], minimum=20) => Math.max(minimum,Math.ceil(Math.max(0,...values.filter(finite).map(Math.abs))/10)*10);

/**
 * Verdict icon color comes from the icon's meaning, never from card order.
 * gain = green (progress or a verified win), decline = red (a matched drop),
 * health = Health pink (cardiac observations), breadth = gold (progress spread across lifts or held steady),
 * watch = neutral gray (still uncertain, keep observing), info = blue (session facts such as time or volume).
 * Keep in sync with VERDICT_ICON_TONES in fitness_agent/coach/schema.py.
 */
export type VerdictTone = 'gain' | 'decline' | 'health' | 'breadth' | 'watch' | 'info';
const VERDICT_TONE_ICONS: Record<VerdictTone, string[]> = {
  gain: ['trending-up', 'arrow-up-right', 'trophy', 'medal', 'check-circle', 'shield-check', 'target', 'mountain', 'sparkles'],
  decline: ['trending-down'],
  health: ['heart-pulse', 'heart', 'activity', 'wave'],
  breadth: ['layers', 'balance', 'network', 'repeat', 'list-check'],
  watch: ['eye', 'search', 'scan', 'microscope', 'flask', 'lightbulb', 'compass', 'focus', 'crosshair', 'flag', 'map-pin', 'book-open', 'neural-brain'],
  info: ['timer', 'calendar', 'gauge', 'chart-bars', 'chart-line', 'dumbbell', 'leaf'],
};
export const verdictTone = (icon?: string): VerdictTone =>
  (Object.keys(VERDICT_TONE_ICONS) as VerdictTone[]).find(tone => VERDICT_TONE_ICONS[tone].includes(icon ?? '')) ?? 'gain';
