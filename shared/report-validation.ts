import type { Exercise, MuscleRadarData, Report } from './report.ts';

// Validate untrusted JSON before treating it as the presentation contract.
type Check = (value: unknown) => boolean;
const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === 'object' && !Array.isArray(value);
const text = (value: unknown): value is string => typeof value === 'string';
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value);
const count = (value: unknown): value is number => finite(value) && Number.isSafeInteger(value) && value >= 0;
const positive = (value: unknown): value is number => count(value) && value > 0;
const nullable = (check: Check): Check => value => value === null || check(value);
const optional = (check: Check): Check => value => value === undefined || check(value);
const list = (check: Check): Check => value => Array.isArray(value) && value.length <= 1000 && value.every(check);
const object = (fields: Record<string, Check>): Check => value => isRecord(value)
  && Object.keys(value).every(key => Object.hasOwn(fields, key))
  && Object.entries(fields).every(([key, check]) => check(value[key]));
const number = nullable(finite);
const analysis = optional(text);
const totals = object({ workouts: count, durationSeconds: count, volumeLbReps: value => finite(value) && value >= 0,
  sets: count, muscles: list(count) });
const radar = object({
  axes: list(text), historyComplete: value => typeof value === 'boolean',
  periods: list(object({ id: value => text(value) && ['30d', '3m', '1y', 'all'].includes(value), current: totals,
    previous: nullable(totals), insight: text })),
});
function validRadar(value: unknown) {
  if (!radar(value)) return false;
  const data = value as MuscleRadarData;
  const size = data.axes.length;
  const sized = (item: { muscles: number[] }) => item.muscles.length === size;
  return size >= 3 && size <= 8 && new Set(data.axes).size === size
    && ['30d', '3m', '1y', 'all'].every(id => data.periods.some(period => period.id === id))
    && new Set(data.periods.map(period => period.id)).size === data.periods.length
    && data.periods.every(period => sized(period.current) && (period.previous === null || sized(period.previous)));
}
const set = object({
  ordinal: count, loadLabel: text, currentReps: nullable(count), previousReps: nullable(count),
  previousLoadLabel: optional(text), comparison: value => text(value) && ['matched', 'unmatched', 'incompatible'].includes(value),
});
const exercise = object({
  id: text, name: text, variant: text, muscle: text,
  thumbnailUrl: optional(value => text(value) && value.startsWith("https://pump-app.s3.eu-west-2.amazonaws.com/")), sets: list(set), workingSets: count,
  currentPosition: optional(positive), totalExercises: optional(positive), previousPosition: optional(nullable(positive)),
  reps: nullable(count), volumeLbReps: number, changePct: number, analysis, records: optional(list(text)),
});
const heartRateWindow = object({
  id: text, name: text, muscle: text, min: finite, mean: finite, max: finite, samples: count,
});
const shape = object({
  version: value => value === '8.0', title: text, dateLabel: text, durationLabel: text,
  exerciseCount: count, workingSets: count, repetitions: nullable(count), volumeLbReps: number, repRange: nullable(text),
  performance: object({ changePct: number, eligible: count, matchedSets: count, referenceLabel: text,
    improved: count, maintained: count, lower: count, referenceNote: text }),
  executive: object({ headline: text, text, highlightId: optional(text), highlightText: optional(text) }),
  muscles: list(object({ name: text, sets: count })), muscleAnalysis: analysis, muscleRadar: optional(validRadar),
  cardio: nullable(object({ average: number, min: number, max: number, calories: number, samples: count,
    originalChartAvailable: value => typeof value === 'boolean', windows: list(heartRateWindow), analysis })),
  exercises: list(exercise),
  workoutTrends: optional(list(object({
    date: value => text(value) && /^\d{4}-\d{2}-\d{2}$/.test(value),
    volumeLbReps: finite, reps: nullable(count), durationSeconds: finite,
  }))),
  trendAnalysis: optional(object(Object.fromEntries(['volume', 'reps', 'duration'].map(metric => [metric,
    optional(object(Object.fromEntries(['last3Months', 'last6Months', 'year', 'allTime']
      .map(range => [range, value => value === undefined || value === null || text(value)]))))])))),
  progression: nullable(object({ repsPrevious: count, repsCurrent: count, repsPct: number, volumePrevious: number,
    volumeCurrentMatched: number, volumeCurrentUnmatched: number, volumePct: number, analysis })),
  // Reports stored before the Hypertrophy Assessment was retired still carry it; it is never rendered.
  hypertrophy: optional(object({ rows: list(object({ title: text, status: text, text })), interpretation: analysis })),
  opportunities: list(object({ title: text, text })), verdict: analysis,
  verdictConclusions: optional(value => Array.isArray(value) && value.length <= 3 && list(object({ icon: optional(text), title: optional(text), text }))(value)),
  references: list(object({ title: text, url: value => text(value) && /^https:\/\/pubmed\.ncbi\.nlm\.nih\.gov\/\d+\/$/.test(value) })),
});

function validPosition(item: Exercise) {
  if (item.currentPosition === undefined) return item.totalExercises === undefined && item.previousPosition === undefined;
  return item.totalExercises !== undefined && item.currentPosition <= item.totalExercises;
}

export function validReport(value: unknown): value is Report {
  if (!shape(value)) return false;
  const report = value as Report;
  const cardio = report.cardio;
  const ids = new Set(report.exercises.map(item => item.id));
  const muscles = new Set(report.muscles.map(item => item.name));
  const { eligible, matchedSets, improved, maintained, lower } = report.performance;
  return ids.size === report.exercises.length && ids.size === report.exerciseCount
    && muscles.size === report.muscles.length
    && eligible === improved + maintained + lower && eligible <= ids.size
    && report.workingSets === report.muscles.reduce((total, item) => total + item.sets, 0)
    && report.workingSets === report.exercises.reduce((total, item) => total + item.workingSets, 0)
    && matchedSets === report.exercises.flatMap(item => item.sets).filter(item => item.comparison === 'matched').length
    && report.exercises.every(item => validPosition(item) && item.workingSets === item.sets.length
      && new Set(item.sets.map(row => row.ordinal)).size === item.sets.length
      && item.sets.every(row => row.comparison !== 'matched' || (count(row.currentReps) && count(row.previousReps))))
    && (report.executive.highlightId === undefined || ids.has(report.executive.highlightId))
    && (!cardio || (new Set(cardio.windows.map(item => item.id)).size === cardio.windows.length
      && cardio.windows.every(item => ids.has(item.id) && item.samples > 0 && item.samples <= cardio.samples
        && item.min > 0 && item.min <= item.mean && item.mean <= item.max)));
}
