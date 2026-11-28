/**
 * Heart rate from Hevy Web's public profile, captured when the webhook arrives.
 *
 * Without a session, Hevy only exposes biometrics for the profile's latest workout, so this has to run
 * right after the workout is saved. One request, no retries: if it fails or the workout is no longer the
 * latest, the workout is stored without it and the Mac can still try.
 * The shape matches cardiovascular.snapshot_from_chart in the Python agent.
 */
import type { Env } from "./types.ts";

type Json = Record<string, unknown>;

const iso = (value: unknown) => {
  const date = typeof value === "number" ? new Date(value * 1000) : typeof value === "string" ? new Date(value) : null;
  if (!date || Number.isNaN(date.getTime())) throw new Error("invalid_date");
  return date.toISOString();
};

export function snapshot(last: Json) {
  const exercises = (Array.isArray(last.exercises) ? last.exercises as Json[] : []).map(exercise => ({
    template_id: (exercise.exercise_template_id as string) ?? null,
    title: (exercise.title as string) || "Ejercicio",
    thumbnail_url: (exercise.custom_exercise_image_url as string) || (exercise.thumbnail_url as string) || null,
    completed_at: (Array.isArray(exercise.sets) ? exercise.sets as Json[] : [])
      .filter(set => set.completed_at).map(set => iso(set.completed_at)).sort(),
  })).filter(exercise => exercise.completed_at.length)
    // Hevy lists exercises in routine order; the last finished set gives the order they were done in.
    .sort((a, b) => a.completed_at.at(-1)!.localeCompare(b.completed_at.at(-1)!));
  const biometrics = (last.biometrics ?? {}) as Json;
  return {
    id: last.id as string, start: iso(last.start_time), end: iso(last.end_time), exercises,
    biometrics: {
      total_calories: biometrics.total_calories ?? null,
      average_heart_rate: biometrics.average_heart_rate ?? null,
      heart_rate_samples: Array.isArray(biometrics.heart_rate_samples) ? biometrics.heart_rate_samples : [],
    },
  };
}

export async function latestPulse(env: Env, workoutId: string, hevyFetch = fetch) {
  if (!env.HEVY_WEB_API_KEY || !env.HEVY_USERNAME) return null;
  try {
    const response = await hevyFetch(`https://api.hevyapp.com/public_user_profile/${encodeURIComponent(env.HEVY_USERNAME)}`, {
      method: "GET", redirect: "manual", signal: AbortSignal.timeout(12000),
      headers: { "Accept": "application/json", "Hevy-Platform": "web", "X-Api-Key": env.HEVY_WEB_API_KEY,
                 "X-Client-Time": String(Math.floor(Date.now() / 1000)) },
    });
    if (!response.ok) return null;
    const last = ((await response.json()) as Json | null)?.last_workout as Json | undefined;
    if (!last || typeof last.id !== "string" || last.id.toLowerCase() !== workoutId) return null;
    const capture = snapshot(last);
    return capture.biometrics.heart_rate_samples.length ? capture : null;
  } catch {
    return null;
  }
}
