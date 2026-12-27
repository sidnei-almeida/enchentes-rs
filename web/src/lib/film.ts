import { count, metres, span } from "./format";
import { isRelief, NAMES, stepAt } from "./risk";
import type { Film, Flood, Place } from "./types";

const HOUR = 3_600_000, ORDER = ["observation", "attention", "alarm"] as const;
const known = new WeakMap<Film, (number | null)[]>();

/** The level at each hour. A gauge that is read twice a day is joined by a line from one reading to the next; one that sends every hour and falls silent is not. */
export function river(film: Film): (number | null)[] {
  const old = known.get(film); if (old) return old;
  const out = [...film.came], heard = film.came.flatMap((c, i) => (c === null ? [] : [i])), gaps = heard.slice(1).map((b, i) => b - heard[i]).sort((a, b) => a - b), most = (gaps[gaps.length >> 1] ?? 1) > 3 ? 14 : 3;
  heard.forEach((b, n) => { const a = heard[n - 1]; if (n && b - a <= most) for (let i = a + 1; i < b; i++) out[i] = Math.round(film.came[a]! + ((film.came[b]! - film.came[a]!) * (i - a)) / (b - a)); });
  known.set(film, out); return out;
}
/** The hour of the film when the river was highest. */
export const topOf = (film: Film) => film.came.reduce((best: number, v, i) => (v !== null && v > (film.came[best] ?? -1e9) ? i : best), 0);
/** What the gauge said last, up to an hour of the film. A gauge that died in the flood must not look like a dry street. */
export function lastSeen(film: Film, at: number): { cm: number; at: number } | null { const line = river(film); for (let i = Math.min(at, line.length - 1); i >= 0; i--) if (line[i] !== null) return { cm: line[i]!, at: film.begins + i * HOUR }; return null; }
/** cm per hour over the last three hours. */
export function paceAt(film: Film, at: number): number | null { const line = river(film), from = Math.max(0, at - 3); return at > from && line[at] !== null && line[from] !== null ? (line[at]! - line[from]!) / (at - from) : null; }

/** Something that happened in a flood. `at` is null when only what came of it is known, not its hour. */
export type Moment = { i: number; at: number | null; kind: "observation" | "attention" | "alarm" | "line" | "top" | "mute" | "step"; text: string; cm: number | null };

/** The flood as a story: the warnings, the river over its levels, where it ran fastest, the top and the way back. `most` is how many of them fit on the screen. */
export function momentsOf(film: Film, flood: Flood, place: Place, most: number): Moment[] {
  const line = river(film), start = Math.round((flood.start - film.begins) / HOUR), top = topOf(film), end = line.length - 1, out: Moment[] = [], time = (i: number) => film.begins + i * HOUR;
  const add = (i: number, kind: Moment["kind"], text: string) => out.push({ i, at: time(i), kind, text, cm: line[i] });

  const said = ORDER.filter((w) => place.scores[w] && (flood[w] ?? 0) > 0);
  for (const h of new Set(said.map((w) => flood[w]!))) { const some = said.filter((w) => flood[w] === h), i = start - h; out.push({ i: Math.max(0, i), at: time(i), kind: some.at(-1)!, text: `${some.map((w, n) => (n ? NAMES[w].toLowerCase() : NAMES[w])).join(" e ")}, ${span(h)} antes da inundação`, cm: i < 0 ? null : line[i] }); }
  if (place.alert !== null) { let i = start; while (i > 0 && line[i - 1] !== null && line[i - 1]! >= place.alert) i--; if (i > 0 && i < start) add(i, "step", "Passou do nível de alerta"); }
  add(start, "line", "Passou do nível de inundação");

  let fast = { by: 0, i: 0 }; for (let i = 3; i <= Math.max(top, start); i++) if (line[i] !== null && line[i - 3] !== null && line[i]! - line[i - 3]! > fast.by) fast = { by: line[i]! - line[i - 3]!, i };
  if (fast.by >= 30) add(fast.i, "step", `Subiu ${metres(fast.by)} em 3 horas`);

  const step = stepAt(place, line[top] ?? 0), reached = step?.homeHigh ? `, até ${count(step.homeHigh)} ${isRelief(place) ? "construções" : "casas"} alcançadas` : "", later = flood.peak - (line[top] ?? 0) > 30;
  if (film.ended || top < end - 3) add(top, later ? "step" : "top", later ? "Máximo que a régua mediu" : `Pico${film.ended ? "" : " até agora"}${reached}`);
  let quiet = -1; for (let i = start; i <= end - 5; i++) if (line[i] === null && line[i - 1] !== null && line.slice(i, i + 6).every((c) => c === null)) { quiet = i; break; }
  if (quiet > 0) { out.push({ i: quiet, at: time(quiet), kind: "mute", text: "A régua parou de enviar", cm: null }); const again = line.findIndex((c, i) => i > quiet && c !== null); if (again > 0) add(again, "step", "A régua voltou a enviar"); }
  if (later) out.push({ i: quiet > 0 ? Math.min(end, quiet + 1) : top, at: null, kind: "top", text: "Pico, medido depois pelas marcas da água", cm: flood.peak });
  const over = line.reduce((last: number, c, i) => (c !== null && c >= place.flood ? i : last), start);
  if (film.ended) { if (line[over + 1] != null) add(over + 1, "step", `Saiu da inundação, ${long(over + 1 - start)} depois`); } else { const last = line.reduce((a: number, c, i) => (c === null ? a : i), 0); add(last, "line", "Última leitura. A enchente continua"); }

  // What is left of the room tells how it went from day to day, or from metre to metre when it all happened in one.
  const free = (i: number) => i > 0 && i <= end && line[i] !== null && !out.some((m) => Math.abs(m.i - i) < (top - start > 72 ? 8 : 2)), more: Moment[] = [];
  if (over - start > 60) for (let i = start + 24; i < over; i += 24) { const by = line[i] !== null && line[i - 24] !== null ? line[i]! - line[i - 24]! : 0; if (Math.abs(by) >= 10 && free(i)) more.push({ i, at: time(i), kind: "step", text: `${by > 0 ? "Subiu" : "Baixou"} ${metres(Math.abs(by))} em um dia`, cm: line[i] }); }
  else { const rise = (line[top] ?? 0) - (line[0] ?? 0), by = rise > 1000 ? 200 : rise > 500 ? 100 : 50; for (let cm = Math.ceil(((line[0] ?? 0) + 1) / by) * by; cm < (line[top] ?? 0); cm += by) { const i = line.findIndex((c, n) => n <= top && c !== null && c >= cm); if (free(i)) more.push({ i, at: time(i), kind: "step", text: `Passou de ${metres(cm, false)}`, cm: line[i] }); } }
  const room = Math.max(0, most - out.length), every = more.length / Math.max(1, room);
  out.push(...(more.length <= room ? more : Array.from({ length: room }, (_, n) => more[Math.floor((n + 0.5) * every)])));
  return out.sort((a, b) => a.i - b.i || (a.at ?? Infinity) - (b.at ?? Infinity)).slice(0, most);
}
export const long = (hours: number) => (hours >= 72 ? `${count(hours / 24)} dias` : span(hours));
