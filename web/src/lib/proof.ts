import type { Flood, Place, Warning } from "./types";

/** How the warnings did in the floods of the past: one try is one warning in one flood. */
export type Said = Exclude<Warning, "none">;
export const SAID: Said[] = ["alarm", "attention", "observation"];
/** A warning that comes later than this helps nobody: it counts as missed. */
export const USEFUL = 3;
export type Try = { place: Place; flood: Flood; /** Hours from the warning to the flood level; null where only the total was kept. */ hours: number | null; good: boolean };

export function triesOf(place: Place, by: Said): Try[] {
  const score = place.scores[by]; if (!score) return [];
  const timed = place.floods.filter((f) => f[by] !== null);
  if (timed.length) return timed.map((flood) => ({ place, flood, hours: flood[by], good: flood[by]! >= USEFUL }));
  return score.warned === score.floods ? place.floods.slice(-score.floods).map((flood) => ({ place, flood, hours: null, good: true })) : [];
}
/** Two places that read the same gauge had the same flood and the same warning: told once, with both names. */
export const tried = (places: Place[], by: Said) => places.filter((p, i) => places.findIndex((q) => q.gauge === p.gauge) === i).flatMap((p) => triesOf(p, by));
export const middle = (all: number[]) => { const s = [...all].sort((a, b) => a - b), i = s.length >> 1; return s.length ? (s.length % 2 ? s[i] : (s[i - 1] + s[i]) / 2) : null; };
export type Proof = { floods: number; warned: number; /** Half of the warnings came at least this long before. */ hours: number | null; falsePerYear: number };
/** The same floods that are on the chart: a number never tells another story than its points. */
export function proofOf(place: Place, by: Said): Proof | null {
  const score = place.scores[by], tries = triesOf(place, by); if (!score) return null;
  return { floods: tries.length || score.floods, warned: tries.length ? tries.filter((t) => t.good).length : score.warned, hours: middle(tries.flatMap((t) => (t.hours === null ? [] : [t.hours]))) ?? score.median, falsePerYear: score.falsePerYear };
}
