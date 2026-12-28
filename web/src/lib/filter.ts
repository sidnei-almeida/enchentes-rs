import { cityOf, type Grade } from "./risk";
import { each } from "./say";
import TOWNS from "./towns.json";
import type { Gauge, Place } from "./types";

/** What the whole panel is about: a river, a situation, both or neither. The map, the cards and the charts all follow it. */
export type Filter = { basin: string | null; grade: Grade | null };
export const ALL: Filter = { basin: null, grade: null };
/** Down the state from the north-west; the two valleys that have a study first. */
export const BASINS = ["Taquari", "Caí", "Uruguai", "Ibicuí", "Quaraí", "Jacuí", "Sinos", "Gravataí", "Guaíba"];
export const basinsOf = each(({ t }): Record<string, string> => ({ Taquari: t("Vale do Taquari", "Taquari Valley"), "Caí": t("Vale do Caí", "Caí Valley"), Uruguai: t("Rio Uruguai", "Uruguay River"), "Ibicuí": t("Bacia do Ibicuí", "Ibicuí Basin"), "Quaraí": t("Rio Quaraí", "Quaraí River"), "Jacuí": t("Rio Jacuí", "Jacuí River"), Sinos: t("Rio dos Sinos", "Sinos River"), "Gravataí": t("Rio Gravataí", "Gravataí River"), "Guaíba": t("Guaíba", "Guaíba") }));

export const fits = (p: Place, grades: Record<string, Grade>, { basin, grade }: Filter) => (!basin || p.basin === basin) && (!grade || grades[p.slug] === grade);

/** The river that the water of a gauge runs to. The national code of a gauge goes down the rivers, so its first digits tell; the coast and the south have none here. */
export function basinOf({ code, river }: Gauge): string | null {
  if (river.includes("Guaíba")) return "Guaíba";
  if (river === "Rio Gravataí") return "Gravataí";
  if (river === "Rio Caí") return "Caí";
  if (["Rio dos Sinos", "Rio Paranhana", "Rio Rolante", "Arroio Caraá"].includes(river)) return "Sinos";
  const n = Number(code.slice(0, 4));
  return n < 7600 || (n >= 7700 && n < 7740) ? "Uruguai" : n < 7700 ? "Ibicuí" : n < 7800 ? "Quaraí" : n >= 8500 && n < 8600 ? "Jacuí" : n >= 8600 && n < 8700 ? "Taquari" : n >= 8700 && n < 8710 ? "Jacuí" : n >= 8710 && n < 8730 ? "Caí" : n >= 8736 && n < 8739 ? "Sinos" : null;
}
/** The gauges of the filter: of the river, or the ones that measure and help to forecast the places of a situation. */
export const gaugesOf = (gauges: Gauge[], places: Place[], { basin, grade }: Filter) => gauges.filter((g) => (!basin || basinOf(g) === basin) && (!grade || places.some((p) => p.gauge === g.code || p.feeds.includes(g.code))));

const plain = (text: string) => text.normalize("NFD").replace(/[\u0300-\u036f'’]/g, "").toLowerCase();
/** Towns by name, with or without accents; the ones that start like it come first. */
export function find(places: Place[], text: string): Place[] {
  const word = plain(text.trim());
  return !word ? [] : places.filter((p) => plain(p.name).includes(word) || plain(p.river).includes(word)).sort((a, b) => Number(plain(b.name).startsWith(word)) - Number(plain(a.name).startsWith(word)) || a.name.localeCompare(b.name));
}

export type Near = { town: string; /** The gauges are in this municipality, and not only near it. */ inside: boolean; some: Place[] };
/** For a municipality that is not the name of any place: the places inside it, or the nearest ones, and the panel says which. */
export function nearTo(places: Place[], text: string): Near[] {
  const word = plain(text.trim()); if (!word || places.some((p) => plain(p.name).includes(word))) return [];
  const like = (TOWNS as [string, string, number, number][]).filter(([name]) => plain(name).split(/[ -]/).some((_, i, all) => all.slice(i).join(" ").startsWith(word.replace(/-/g, " ")))).sort((a, b) => Number(plain(b[0]).startsWith(word)) - Number(plain(a[0]).startsWith(word))).slice(0, 4);
  return like.map(([town, code, lat, lon]) => {
    const own = places.filter((p) => cityOf(p.slug) === code), far = (p: Place) => Math.hypot((p.lon - lon) * 0.87, p.lat - lat);
    return { town, inside: own.length > 0, some: own.length ? own : [...places].sort((a, b) => far(a) - far(b)).slice(0, like.length > 2 ? 2 : 4) };
  });
}
