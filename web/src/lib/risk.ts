import DRAWN from "./drawn.json";
import { ago, metres } from "./format";
import type { Gauge, Hour, Place, Step, Warning } from "./types";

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

/** Whether the gauge spoke in the last hours. */
export const isFresh = (p: Place, now: number) => p.hours.length > 0 && now - p.hours.at(-1)![0] < 6 * HOUR;
/** The highest the forecast says the river can get. */
export const mostOf = (p: Place) => (p.forecast ? Math.max(...p.forecast.ahead.map((a) => a.high)) : null);
/** The level now, and its age when it is too old to be called now. */
export const levelOf = (p: Place, now: number) => { const last = p.hours.at(-1); return !last ? "sem leitura" : isFresh(p, now) ? metres(last[1]) : `${metres(last[1])}, ${ago(now - last[0])}`; };
/** "Inundação em 1 lugar, alarme em 3", from the worst. */
export function summary(grades: Grade[]): string {
  const some = GRADES.filter((g) => g !== "none" && grades.includes(g)).map((g) => ({ g, n: grades.filter((one) => one === g).length }));
  return some.length ? some.map(({ g, n }, i) => (i ? `${NAMES[g].toLowerCase()} em ${n}` : `${NAMES[g]} em ${n} ${n === 1 ? "lugar" : "lugares"}`)).join(", ") : "Nenhum aviso agora";
}
/** Why nothing can be said of a place. */
export function silence(p: Place, now: number): string {
  const last = p.hours.at(-1);
  if (!isFresh(p, now)) return `${last ? `A última leitura da régua foi ${ago(now - last[0])}.` : "A régua não envia leitura há dias."} Não dá para dizer que está seguro.`;
  return `${p.forecast ? `A última previsão é de ${ago(now - p.forecast.made)}.` : "Não há previsão para este lugar agora."} O nível é o medido, mas não dá para dizer o que vem.`;
}

/** How rare a level is for a gauge with no official flood level: 0 common, 1 higher than 90% of its readings, 2 higher than 99%. */
export const rareOf = (g: Gauge) => (!g.last || !g.marks ? 0 : g.last[1] >= g.marks[2] ? 2 : g.last[1] >= g.marks[1] ? 1 : 0);
/** Some of these are asked every six hours when no river is high, so their silence takes longer to notice. */
export const isSpeaking = (g: Gauge, now: number) => g.last !== null && now - g.last[0] < 9 * HOUR;

/** What a place is in now. A silent gauge or a late forecast is never shown as calm. */
export function gradeOf(p: Place, now: number): Grade {
  const last = p.hours.at(-1), fresh = isFresh(p, now), told = p.forecast && now - p.forecast.hour < 9 * HOUR;
  if (fresh && last![1] >= p.flood) return "flood";
  if (told && p.forecast!.warning !== "none") return p.forecast!.warning;
  // Above the official alert level the river is watched, whatever the forecast says.
  if (fresh && p.alert && last![1] >= p.alert) return "observation";
  return fresh && told ? "none" : "blind";
}

/** The row of the table for a level: always the next one up, because too few is the dangerous mistake. */
export function stepAt(p: Place, cm: number): Step | null {
  if (cm < p.flood && cm < (p.steps.find((s) => s.homeHigh > 0)?.level ?? p.flood)) return null;
  return p.steps.find((s) => s.level >= cm) ?? p.steps.at(-1) ?? null;
}
/** How far a level is on the way from a common day (0) to the flood level (1). */
export const share = (p: Place, cm: number) => (cm - p.usual) / (p.flood - p.usual);
type Drawn = { from: string; levels: number[]; guess: boolean; steps?: number[][]; /** Floods that the radar saw there, and whether the satellites of May 2024 did. */ seen?: number; may?: boolean };
/** The water that was drawn for a place, level by level, and whether the terrain had to say where it goes. */
export const drawnOf = (p: Place) => (DRAWN as Record<string, Drawn>)[p.slug] ?? null;
/** Who checked the water that was drawn. */
export const seenOf = (p: Place) => ({ radar: drawnOf(p)?.seen ?? 0, may: drawnOf(p)?.may ?? false });
/** The file with the water at a level: the next one drawn above it, because showing too little would be the dangerous mistake. */
export function waterAt(p: Place, cm: number): string | null {
  const d = drawnOf(p);
  return !d || cm < d.levels[0] ? null : `${d.from}/${d.levels.find((l) => l >= cm) ?? d.levels.at(-1)}`;
}
/** Average cm per hour over the last three hours. */
export function speedFrom(hours: Hour[]): number | null {
  const last = hours.at(-1), before = last && hours.findLast(([at]) => at <= last[0] - 3 * HOUR && at >= last[0] - 5 * HOUR);
  return last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null;
}
export const speedOfPlace = (p: Place) => speedFrom(p.hours);
export const reaches = (p: Place) => Math.max(p.steps.at(-1)?.level ?? 0, p.flood * 1.1, mostOf(p) ?? 0, ...p.hours.map((h) => h[1]), ...p.floods.map((f) => f.peak));
/** An estimate is not exact to the last building: rounded up, two figures or so. */
const rough = (n: number) => { const by = n < 20 ? 1 : n < 1000 ? 10 : n < 10_000 ? 100 : 1000; return Math.ceil(n / by) * by; };
/** What each level reaches in a place that no study covers: every building on the water drawn from the terrain. */
export const reliefOf = (slug: string): Step[] => ((DRAWN as Record<string, Drawn>)[slug]?.steps ?? []).map(([level, built, schools, health]) => ({ level, source: "relief" as const, home: rough(built), homeLow: rough(built), homeHigh: rough(built), schoolHigh: schools, healthHigh: health, floods: 0, hours: null, fastest: null }));
export const isRelief = (p: Place) => p.steps[0]?.source === "relief";
/** What is counted there: homes come from the addresses of the census, buildings from the air and may be a shed. */
export const thingsOf = (p: Place) => (isRelief(p) ? "construções" : "casas");
/** Towns with walls against the river. */
export const isWalled = (p: Place) => ["porto-alegre", "sao-leopoldo", "campo-bom"].includes(p.slug);
/** Places where a study says what each level reaches. */
export const isStudied = (p: Place) => p.steps.length > 0;
