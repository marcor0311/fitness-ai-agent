/** Presentation contract: numbers must come from the existing deterministic backend. */
export type MaybeNumber = number | null;
export type SetRow = { ordinal: number; loadLabel: string; currentReps: MaybeNumber; previousReps: MaybeNumber; previousLoadLabel?: string; comparison: 'matched' | 'unmatched' | 'incompatible' };
export type Exercise = { id: string; name: string; variant: string; muscle: string; thumbnailUrl?: string; currentPosition?: number; totalExercises?: number; previousPosition?: number | null; sets: SetRow[]; workingSets: number; reps: MaybeNumber; volumeLbReps: MaybeNumber; changePct: MaybeNumber; analysis?: string; records?: string[] };
export type Muscle = { name: string; sets: number };
export type HRWindow = { id: string; name: string; muscle: string; min: number; max: number; mean: number; samples: number };
export type WorkloadPeriodId = '30d' | '3m' | '1y' | 'all';
export type WorkloadTotals = { workouts: number; durationSeconds: number; volumeLbReps: number; sets: number; muscles: number[] };
export type MuscleRadarData = {
  axes: string[];
  historyComplete: boolean;
  periods: { id: WorkloadPeriodId; current: WorkloadTotals; previous: WorkloadTotals | null; insight: string }[];
};
export type TrendRange = 'last3Months' | 'last6Months' | 'year' | 'allTime';
export type WorkoutTrend = { date: string; volumeLbReps: number; reps: MaybeNumber; durationSeconds: number };
export type Report = {
  version: '8.0'; title: string; dateLabel: string; durationLabel: string;
  exerciseCount: number; workingSets: number; repetitions: MaybeNumber; volumeLbReps: MaybeNumber; repRange: string | null;
  performance: { changePct: MaybeNumber; eligible: number; matchedSets: number; referenceLabel: string; improved: number; maintained: number; lower: number; referenceNote: string };
  executive: { headline: string; text: string; highlightId?: string; highlightText?: string };
  muscles: Muscle[]; muscleAnalysis?: string; muscleRadar?: MuscleRadarData;
  cardio: null | { average: MaybeNumber; min: MaybeNumber; max: MaybeNumber; calories: MaybeNumber; samples: number; originalChartAvailable: boolean; windows: HRWindow[]; analysis?: string };
  exercises: Exercise[];
  workoutTrends?: WorkoutTrend[];
  trendAnalysis?: Partial<Record<'volume' | 'reps' | 'duration', Partial<Record<TrendRange, string | null>>>>;
  progression: null | { repsPrevious: number; repsCurrent: number; repsPct: MaybeNumber; volumePrevious: MaybeNumber; volumeCurrentMatched: MaybeNumber; volumeCurrentUnmatched: MaybeNumber; volumePct: MaybeNumber; analysis?: string };
  opportunities: { title: string; text: string }[];
  verdict?: string; verdictConclusions?: { icon?: string; title?: string; text: string }[]; references: { title: string; url: string }[];
};
