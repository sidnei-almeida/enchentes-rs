import DRAWN from "./drawn.json";
import { ago, decimal, metres } from "./format";
import TOWN from "./town.json";
import type { Forecast, Gauge, Hour, Pass, Place, Step, Warning } from "./types";

const HOUR = 3_600_000;
export type Grade = "flood" | Warning | "blind";
export const GRADES: Grade[] = ["flood", "alarm", "attention", "observation", "blind", "none"];
export const NAMES: Record<Grade, string> = { flood: "Inundação", alarm: "Alarme", attention: "Atenção", observation: "Observação", blind: "Sem leitura", none: "Sem aviso" };
export const MEANS: Record<Grade, string> = {
  flood: "O rio já passou do nível de inundação.",
  alarm: "O rio deve passar do nível de inundação.",
  attention: "O rio pode passar do nível de inundação.",
  observation: "O rio passou do nível de alerta, ou há temporal previsto por perto.",
  blind: "A régua ou a previsão está atrasada. Não dá para dizer que está seguro.",
  none: "O rio está baixo e a previsão não chega ao nível de inundação.",
};
/** How far the forecast of a place looks: 12 hours or two days. */
export const hoursOf = (p: Place) => p.forecast?.ahead.at(-1)?.h ?? 12;
/** The same for one place, with its own hours and the reason. */
export function meansOf(p: Place, grade: Grade): string {
  const soon = `nas próximas ${hoursOf(p)} horas`, last = p.hours.at(-1)?.[1] ?? 0;
  if (grade === "alarm") return `O rio deve passar do nível de inundação ${soon}.`;
  if (grade === "attention") return `O rio pode passar do nível de inundação ${soon}.`;
  if (grade === "observation") return p.forecast?.warning === "observation" ? "Há temporal previsto por perto. Se cair nesta bacia, o rio pode inundar." : `O rio está acima do nível de alerta, ${metres(p.alert!)}. A previsão não chega à inundação ${soon}.`;
  if (grade === "none") return p.attention && last >= p.attention ? `O rio está acima do nível de atenção, ${metres(p.attention)}, e a previsão não chega à inundação ${soon}.` : `A previsão não passa do nível de inundação ${soon}.`;
  return MEANS[grade];
}

/** A forecast older than this says nothing of what comes. */
const LATE = 9 * HOUR;
/** What of the forecasts still holds: none that is late, and where the gauge speaks no hour that is already gone. The key changes only when this does. */
export const holds = (places: Place[], now: number) => places.map((p) => (!p.forecast ? "" : now - p.forecast.hour >= LATE && !p.old ? "late" : isFresh(p, now) ? p.forecast.ahead.filter((a) => p.forecast!.hour + a.h * HOUR > now).length : "all")).join();
export const held = (places: Place[], key: string): Place[] => { const is = key.split(","); return places.map((p, i) => { const f = p.forecast, n = is[i]; return !f || n === "all" || Number(n) === f.ahead.length ? p : n === "late" || !Number(n) ? { ...p, forecast: null, late: f.made } : { ...p, forecast: { ...f, ahead: f.ahead.slice(-Number(n)) } }; }); };

/** Whether the gauge spoke in the last hours. */
export const speaks = (p: Place, now: number) => p.hours.length > 0 && now - p.hours.at(-1)![0] < 6 * HOUR;
/** Whether its level can be shown: it spoke in the last hours, or whoever looks asked for the last reading, however old. */
export const isFresh = (p: Place, now: number) => p.hours.length > 0 && (p.old || speaks(p, now));
/** Readings older than this mean that a run was missed: the site then asks for them by itself (ana.ts). */
export const OVERDUE = 2 * HOUR;
/** The last time that any gauge spoke. */
export const contactOf = (places: Place[]) => Math.max(0, ...places.map((p) => p.hours.at(-1)?.[0] ?? 0));
/** Places and gauges by the last thing known of them. What is late is marked, and never passes for the river of now. */
export const lateOnes = (places: Place[], now: number) => places.map((p) => Number(p.hours.length > 0 && (!speaks(p, now) || (p.forecast !== null && now - p.forecast.hour >= LATE)))).join("");
export const muteOnes = (gauges: Gauge[], now: number) => gauges.map((g) => Number(g.last !== null && !isSpeaking(g, now))).join("");
export const byLast = <T extends Place | Gauge>(all: T[], which: string): T[] => (which.includes("1") ? all.map((one, i) => (which[i] === "1" ? { ...one, old: true } : one)) : all);
/** Hours between one reading and the next, as this gauge has been sending them. */
const rhythm = (hours: Hour[]) => { const gaps = hours.slice(-9).slice(1).map(([at], i) => at - hours.slice(-9)[i][0]).sort((a, b) => a - b); return gaps[gaps.length >> 1] ?? HOUR; };
/** With its sensor broken a gauge still has the two readings of the day that are made at seven and at five. */
export const isSparse = (hours: Hour[]) => rhythm(hours) > 3 * HOUR;
/** The hours that a chart shows: three days up to now or, once the gauge has been silent for a day, up to its last reading, so that no chart is empty where there is something known. */
export function shownOf(hours: Hour[], forecast: Forecast | null, now: number, reach: number) {
  const last = hours.at(-1)?.[0] ?? now, late = now - last > 24 * HOUR, start = (late ? last : now) - 72 * HOUR, told = forecast !== null && forecast.hour + reach * HOUR > now;
  const seen = hours.filter(([at]) => at >= start).map(([at, cm]) => ({ at, cm })), first = seen[0], before = hours.findLast(([at]) => at < start);
  // The line comes in from the edge when the reading before it is near enough to be joined.
  if (first && before && first.at - before[0] <= (isSparse(hours) ? 14.5 : 3.5) * HOUR) seen.unshift({ at: start, cm: before[1] + ((first.cm - before[1]) * (start - before[0])) / (first.at - before[0]) });
  return { start, end: late && !told ? last + 12 * HOUR : now + reach * HOUR, seen, late };
}
/** Less than this is a puddle or a mistake of the radar, and not a flood. */
export const PUDDLE = 0.3;
/** What the radar has to say about a place, in a sentence. */
export const seenBy = (p: Pass, flood: number) => (p.wind || p.km2 === null ? "o vento atrapalhou a imagem" : p.km2 < PUDDLE ? "nada alagado à vista" : `${decimal(p.km2)} km² ${p.cm !== null && p.cm >= flood ? "alagados à vista" : "de baixada com água"}`);
/** Of when what is shown is, for a place shown by the last thing known. */
export const sinceOf = (p: Place, now: number) => (!p.old || !p.hours.length ? "" : !speaks(p, now) ? `Pela última leitura, ${ago(now - p.hours.at(-1)![0])}.` : p.forecast ? `Pela última previsão, ${ago(now - p.forecast.made)}.` : "");
/** The highest the forecast says the river can get. */
export const mostOf = (p: Place) => (p.forecast ? Math.max(...p.forecast.ahead.map((a) => a.high)) : null);
/** The level now, and its age when it is too old to be called now. */
export const levelOf = (p: Place, now: number) => { const last = p.hours.at(-1); return !last ? "sem leitura" : speaks(p, now) ? metres(last[1]) : `${metres(last[1])}, ${ago(now - last[0])}`; };
/** "Inundação em 1 lugar, alarme em 3", from the worst. */
export function summary(grades: Grade[]): string {
  const some = GRADES.filter((g) => g !== "none" && grades.includes(g)).map((g) => ({ g, n: grades.filter((one) => one === g).length }));
  return some.length ? some.map(({ g, n }, i) => (i ? `${NAMES[g].toLowerCase()} em ${n}` : `${NAMES[g]} em ${n} ${n === 1 ? "lugar" : "lugares"}`)).join(", ") : "Nenhum aviso agora";
}
/** Why nothing can be said of a place. */
export function silence(p: Place, now: number): string {
  const last = p.hours.at(-1);
  if (!speaks(p, now)) return `${last ? `A última leitura da régua foi ${ago(now - last[0])}.` : "A régua não envia leitura há dias."} Não dá para dizer que está seguro.`;
  const made = p.forecast?.made ?? p.late;
  return `${made ? `A última previsão é de ${ago(now - made)}.` : "Não há previsão para este lugar agora."} O nível é o medido, mas não dá para dizer o que vem.`;
}

/** How rare a level is for a gauge with no official flood level: 0 common, 1 higher than 90% of its readings, 2 higher than 99%. */
export const rareOf = (g: Gauge) => (!g.last || !g.marks ? 0 : g.last[1] >= g.marks[2] ? 2 : g.last[1] >= g.marks[1] ? 1 : 0);
/** Some of these are asked every six hours when no river is high, so their silence takes longer to notice. */
export const isSpeaking = (g: Gauge, now: number) => g.last !== null && (g.old || now - g.last[0] < 9 * HOUR);

/** What a place is in now. A silent gauge or a late forecast is never shown as calm, not even by its last reading: only its warnings are. */
export function gradeOf(p: Place, now: number): Grade {
  const last = p.hours.at(-1), fresh = isFresh(p, now), told = p.forecast && (p.old || now - p.forecast.hour < LATE);
  if (fresh && last![1] >= p.flood) return "flood";
  if (told && p.forecast!.warning !== "none") return p.forecast!.warning;
  // Above the official alert level the river is watched, whatever the forecast says.
  if (fresh && p.alert && last![1] >= p.alert) return "observation";
  return fresh && told && !p.old ? "none" : "blind";
}

/** The row of the table for a level: always the next one up, because too few is the dangerous mistake. */
export function stepAt(p: Place, cm: number): Step | null {
  if (cm < p.flood && cm < (p.steps.find((s) => s.homeHigh > 0)?.level ?? p.flood)) return null;
  return p.steps.find((s) => s.level >= cm) ?? p.steps.at(-1) ?? null;
}
/** How far a level is on the way from a common day (0) to the flood level (1). */
export const share = (p: Place, cm: number) => (cm - p.usual) / (p.flood - p.usual);
type Drawn = { from: string; levels: number[]; guess: boolean; /** Floods seen from above, by radar or in a photo, that corrected the water there, and whether the satellites of May 2024 did. */ seen?: number; may?: boolean };
/** The water that was drawn for a place, level by level, and whether the terrain had to say where it goes. */
export const drawnOf = (p: Place) => (DRAWN as Record<string, Drawn>)[p.slug] ?? null;
/** Who checked the water that was drawn. */
export const seenOf = (p: Place) => ({ above: drawnOf(p)?.seen ?? 0, may: drawnOf(p)?.may ?? false });
/** The file with the water at a level: the next one drawn above it, because showing too little would be the dangerous mistake. */
export function waterAt(p: Place, cm: number): string | null {
  const d = drawnOf(p);
  return !d || cm < d.levels[0] ? null : `${p.slug}/${d.levels.find((l) => l >= cm) ?? d.levels.at(-1)}`;
}
/** Average cm per hour over the last three hours. */
export function speedFrom(hours: Hour[]): number | null {
  const last = hours.at(-1), before = last && hours.findLast(([at]) => at <= last[0] - 3 * HOUR && at >= last[0] - 5 * HOUR);
  return last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null;
}
export const speedOfPlace = (p: Place) => speedFrom(p.hours);
export const reaches = (p: Place) => Math.max(p.steps.at(-1)?.level ?? 0, p.flood * 1.1, mostOf(p) ?? 0, ...p.hours.map((h) => h[1]), ...p.floods.map((f) => f.peak));
/** An estimate is not exact to the last building: rounded up, two figures or so. */
export const rough = (n: number) => { const by = n < 20 ? 1 : n < 1000 ? 10 : n < 10_000 ? 100 : 1000; return Math.ceil(n / by) * by; };
/** What there is under water at each level that is drawn, inside the municipality (pipeline/town.py): the same points as on the map. */
type Town = { town: string; levels: number[]; home: number[]; firm: number[]; farm: number[]; school: number[]; health: number[]; safety: number[]; public: number[]; homes: number; firms: number };
const townOf = (slug: string) => (TOWN as Record<string, Town>)[slug];
/** The municipality of a place: two places in one share its homes. */
export const cityOf = (slug: string) => townOf(slug)?.town ?? slug;
/** What each level reaches in a place that no study covers: the homes of the census on the water drawn from the terrain. */
export const reliefOf = (slug: string): Step[] => { const t = townOf(slug); return (t?.levels ?? []).map((level, i) => ({ level, source: "relief" as const, home: rough(t.home[i]), homeLow: rough(t.home[i]), homeHigh: rough(t.home[i]), schoolHigh: t.school[i], healthHigh: t.health[i], floods: 0, hours: null, fastest: null })); };
export type Also = { school: number; health: number; safety: number; public: number; firm: number };
/** What else is reached at a level. Always the next level drawn, like the homes. */
export function alsoAt(p: Place, cm: number | null): Also | null {
  const t = townOf(p.slug); if (!t || cm === null) return null;
  const at = t.levels.findIndex((l) => l >= cm), i = at < 0 ? t.levels.length - 1 : at, on = cm >= Math.min(p.flood, t.levels[0]);
  return { school: on ? t.school[i] : 0, health: on ? t.health[i] : 0, safety: on ? t.safety[i] : 0, public: on ? t.public[i] : 0, firm: on ? rough(t.firm[i]) : 0 };
}
/** All the homes of the municipality, and the part of them that some are. */
export const homesIn = (p: Place) => townOf(p.slug)?.homes ?? 0;
export const partOf = (p: Place, homes: number) => homes / Math.max(1, homesIn(p));
/** All the rivers at once: 0 is the flood level of each one, 1 the highest that its gauge has on record. */
export const levelAt = (p: Place, part: number) => { const top = Math.max(p.flood + 50, ...p.floods.map((f) => f.peak)); return Math.round((p.flood + part * (top - p.flood)) / 10) * 10; };
/** The homes that a level reaches, none under the flood level of the study. */
export const homesAt = (p: Place, cm: number | null) => (cm === null ? 0 : (stepAt(p, cm)?.homeHigh ?? 0));
export const isRelief = (p: Place) => p.steps[0]?.source === "relief";
/** Towns with walls against the river. */
export const isWalled = (p: Place) => ["porto-alegre", "sao-leopoldo", "campo-bom"].includes(p.slug);
/** Places where a study says what each level reaches. */
export const isStudied = (p: Place) => p.steps.length > 0;
