import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";
import { COMMON, KINDS } from "./icons";
import type { Grade } from "./risk";
import type { Lang } from "./say";
import { UNDER } from "./water";

export const NOTHING = { type: "FeatureCollection" as const, features: [] };
const wide = (far: number, near: number) => ["interpolate", ["exponential", 1.6], ["zoom"], 6, far, 15, near] as never;
const FONT = ["Inter", "sans-serif"];
const river = (size: number) => ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], size]] as never;
const empty = { type: "geojson" as const, data: NOTHING };
const polygon = ["==", ["geometry-type"], "Polygon"] as never;
const by = (...stops: number[]) => ["interpolate", ["linear"], ["zoom"], ...stops] as never;
const GROUND = "#0b0d0f", LAND = "#111417";

/** Buildings: graphite while dry. Wet, they tell how deep the water is there: wine where it is arriving, the full red of the brand the deeper it gets. */
export const DEPTHS: [number, string][] = [[0, "#8c2f39"], [60, "#a62f3b"], [150, "#c4303f"], [300, "#e13142"], [600, "#ff3244"]];
export const built = (cm: number | null, next: number | null = null): ExpressionSpecification => (cm === null && next === null ? ["literal", "#2e2e33"] : ["case", ["==", ["get", "l"], 0], "#2e2e33", ["<=", ["get", "l"], cm ?? -1], ["interpolate", ["linear"], ["-", cm ?? 0, ["get", "l"]], ...DEPTHS.flat()], ["<=", ["get", "l"], next ?? -1], "#9c8782", "#36363c"]) as ExpressionSpecification;
export const WARM: Partial<Record<Grade, string>> = { flood: "#ff3244", alarm: "rgba(255, 50, 68, 0.55)", attention: "rgba(240, 145, 47, 0.6)" };
/** The municipalities that have a warning, in its colour. */
export const calling = (grade: Grade) => WARM[grade] ?? null;
/** How strong each municipality is in what the whole state shows: the same red all over, as clear as the ground lets it be, and the border tells the most. */
export const heated = (n: number) => `rgba(255, 50, 68, ${(0.2 + 0.8 * n).toFixed(2)})`;
/** The colour of a municipality is a state of it: changing one does not make the map read all of them again. */
const TINT = ["to-color", ["coalesce", ["feature-state", "c"], "rgba(0,0,0,0)"]] as unknown as ExpressionSpecification;
export const HEATED = by(6, 0.22, 9, 0.16, UNDER, 0), CALLED = by(6, 0.1, 9, 0.08, UNDER, 0);
/** From far only what the water has reached is on the map; the rest comes close to the streets. */
export const reachedOnly = (cm: number | null): ExpressionSpecification => ["step", ["zoom"], ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], 1, 0], 14, 1] as ExpressionSpecification;
export const service = (cm: number | null): ExpressionSpecification => ["concat", ["get", "k"], ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], "1", "0"]];
/** Where the signs do not all fit, those with water come first, and among them a hospital before a shop. */
export const first = (cm: number | null): ExpressionSpecification => ["+", ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], 0, 20], ["match", ["get", "k"], ...KINDS.flatMap((k, i) => [k, i]), 19]] as unknown as ExpressionSpecification;
export const of = (slug: string | null) => ["==", ["get", "s"], slug ?? ""] as never;

/** What changes on the map over the photo of the satellites: the ground lets it through, the streets are light lines, and a dry building is only
 * drawn from so close that the photo has no more to show. */
export const OVER: [layer: string, what: string, plain: unknown, photo: unknown][] = [
  ["land", "fill-opacity", 1, 0],
  ["outside", "fill-opacity", 0, by(6, 0.8, 9, 0.62, UNDER + 0.8, 0)],
  ["lakes", "fill-opacity", by(9.5, 1, UNDER, 0.55), 0],
  ["veil", "fill-opacity", by(7, 0.45, 10, 0.66), by(7, 0.45, 10, 0.5)],
  ["streets", "line-opacity", 1, ["interpolate", ["linear"], ["zoom"], 12, ["match", ["get", "k"], "main", 0.55, "mid", 0.3, 0.1], 15, ["match", ["get", "k"], "main", 0.45, "mid", 0.34, 0.26]]],
  ["streets", "line-color", ["match", ["get", "k"], "main", "#5d5d66", "mid", "#414148", "#2b2b30"], ["match", ["get", "k"], "main", "#e9e6de", "mid", "#cfccc4", "#a9a69f"]],
];
export const dryOver = (cm: number | null, next: number | null, photo: boolean): ExpressionSpecification => {
  const wet = ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], Math.max(cm ?? -1, next ?? -1)]];
  return (photo ? ["interpolate", ["linear"], ["zoom"], 11.2, 0, 12.2, ["case", wet, 1, 0], 14.2, ["case", wet, 1, 0], 15.6, ["case", wet, 1, 0.6]] : by(11.2, 0, 12.2, 1)) as unknown as ExpressionSpecification;
};

/** The water that the map draws by itself where the moving water cannot run. */
export const STILL = ["streams", "rivers", "great", "beds", "now", "flood", "deep", "shore", "end", "guess"];
/** What belongs to the rivers: on the whole state only when the reader asks for them. */
export const ALONG = ["river-names", "gauges", "gauge-levels"];
/** What the map writes in each language: the word for a river, and what has no name of its own. */
const NAME = ["get", "n"] as unknown as ExpressionSpecification, cut = (from: number) => ["concat", ["slice", NAME, from], " River"], starts = (text: string) => ["==", ["slice", NAME, 0, text.length], text];
const RIVER = ["case", ["==", NAME, "Rio Uruguai"], "Uruguay River", ["==", NAME, "Rio Jaguarão / Río Yaguarón"], "Jaguarão River", ...["Rio dos ", "Rio das ", "Rio da ", "Rio do ", "Rio "].flatMap((text) => [starts(text), cut(text.length)]), NAME] as unknown as ExpressionSpecification;
const near = (text: ExpressionSpecification) => ["step", ["zoom"], "", 14.8, text] as unknown as ExpressionSpecification;
export const NAMED: Record<Lang, [string, ExpressionSpecification][]> = { pt: [["river-names", NAME], ["services", near(NAME)]], en: [["river-names", RIVER], ["services", near(["match", NAME, ...Object.entries(COMMON).flat(), NAME] as unknown as ExpressionSpecification)]] };

export const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    state: { type: "geojson", data: "/map/state.json" }, grid: { type: "geojson", data: "/map/grid.json" }, beds: { type: "geojson", data: "/map/beds.json", tolerance: 0.2 },
    limits: { type: "geojson", data: "/map/limits.json", promoteId: "s" }, outside: empty, veil: empty, streets: empty, now: empty, flood: empty, deep: empty, ran: empty, built: empty, services: empty, gauges: empty,
  },
  layers: [
    // What is around the state, and from close the land too, is the page behind the map: so the moving water can lie between it and the streets.
    { id: "land", type: "fill", source: "state", filter: ["==", ["get", "t"], "state"], maxzoom: UNDER, paint: { "fill-color": LAND, "fill-antialias": false } },
    // Over the photo only: what is not the state stays in the dark.
    { id: "outside", type: "fill", source: "outside", paint: { "fill-color": GROUND, "fill-opacity": 0, "fill-antialias": false } },
    { id: "places", type: "fill", source: "limits", paint: { "fill-color": "#ffffff", "fill-opacity": by(6, 0.035, 9.5, 0.02, UNDER, 0) } },
    { id: "lakes", type: "fill", source: "state", filter: ["==", ["get", "t"], "lake"], paint: { "fill-color": GROUND, "fill-opacity": by(9.5, 1, UNDER, 0.55) } },
    { id: "grid", type: "line", source: "grid", maxzoom: 10, paint: { "line-color": "#ffffff", "line-width": 0.7, "line-opacity": by(6, 0.055, 8.5, 0.045, 10, 0) } },
    { id: "called", type: "fill", source: "limits", maxzoom: UNDER, paint: { "fill-color": TINT, "fill-opacity": CALLED } },
    { id: "towns", type: "line", source: "state", filter: ["==", ["get", "t"], "town"], maxzoom: 11.5, paint: { "line-color": "#23272b", "line-width": by(6, 0.6, 9, 0.8, 13, 1) } },
    { id: "edge", type: "line", source: "state", filter: ["==", ["get", "t"], "state"], maxzoom: 11.5, layout: { "line-join": "round" }, paint: { "line-color": "#9ea1a4", "line-width": by(6, 0.9, 11, 0.8) } },
    { id: "streams", type: "line", source: "state", filter: river(3), paint: { "line-color": "#192226", "line-width": wide(0.6, 2) } },
    { id: "ran", type: "fill", source: "ran", filter: polygon, paint: { "fill-color": "#d9c48f", "fill-opacity": ["case", ["==", ["get", "l"], "seen"], 0.34, 0.13] } },
    { id: "now", type: "fill", source: "now", minzoom: 8, filter: polygon, paint: { "fill-color": "#23363f", "fill-opacity": 0.8 } },
    { id: "flood", type: "fill", source: "flood", filter: polygon, paint: { "fill-color": "#23363f", "fill-opacity": 0.7 } },
    { id: "deep", type: "fill", source: "deep", filter: polygon, paint: { "fill-color": "#365059", "fill-opacity": 0.6 } },
    { id: "streets", type: "line", source: "streets", minzoom: 11, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": ["match", ["get", "k"], "main", "#5d5d66", "mid", "#414148", "#2b2b30"], "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 11, ["match", ["get", "k"], "main", 1.1, 0.35], 16, ["match", ["get", "k"], "main", 8, "mid", 6, 4.5]] } },
    { id: "rivers", type: "line", source: "state", filter: river(2), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#243238", "line-width": wide(1.2, 4) } },
    { id: "great", type: "line", source: "state", filter: river(1), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#30444c", "line-width": wide(2.4, 5) } },
    { id: "beds", type: "fill", source: "beds", minzoom: 10, paint: { "fill-color": "#30444c" } },
    { id: "built", type: "fill", source: "built", minzoom: 11.2, paint: { "fill-color": built(null), "fill-opacity": by(11.2, 0, 12.2, 1) } },
    { id: "shore", type: "line", source: "flood", filter: ["==", ["get", "l"], "shore"], paint: { "line-color": "#839aa3", "line-width": wide(0.4, 1.8) } },
    // Where the study ended the water goes on, and where the terrain drew it the edge is not exact: neither gets a firm shore.
    { id: "end", type: "line", source: "flood", filter: ["==", ["get", "l"], "end"], paint: { "line-color": "#839aa3", "line-width": 1.4, "line-dasharray": [1, 3], "line-opacity": 0.7 } },
    { id: "guess", type: "line", source: "flood", filter: ["==", ["get", "g"], 1], paint: { "line-color": "#839aa3", "line-width": 1.2, "line-dasharray": [3, 2], "line-opacity": 0.8 } },
    { id: "ran-edge", type: "line", source: "ran", filter: ["in", ["get", "l"], ["literal", ["shore", "seen"]]], paint: { "line-color": "#d9c48f", "line-width": 1.3, "line-opacity": 0.85 } },
    // The chosen municipality stays in the light and the rest of the map goes dark.
    { id: "veil", type: "fill", source: "veil", filter: polygon, paint: { "fill-color": GROUND, "fill-opacity": by(7, 0.45, 10, 0.66), "fill-antialias": false } },
    { id: "called-edge", type: "line", source: "limits", maxzoom: 11.8, layout: { "line-join": "round" }, paint: { "line-color": TINT, "line-width": by(6, 0.8, 11, 1.1), "line-opacity": by(10.5, 0.62, 11.8, 0) } },
    { id: "lit-edge", type: "line", source: "limits", maxzoom: UNDER, filter: of(null), layout: { "line-join": "round" }, paint: { "line-color": "#c9c9cf", "line-width": by(6, 0.9, 12, 1.1) } },
    { id: "own-land", type: "line", source: "veil", minzoom: UNDER, filter: ["==", ["get", "l"], "edge"], layout: { "line-join": "round" }, paint: { "line-color": "#fbfcfe", "line-width": 1, "line-opacity": 0.75 } },
    { id: "own-edge", type: "line", source: "limits", maxzoom: UNDER, filter: of(null), layout: { "line-join": "round" }, paint: { "line-color": "#fbfcfe", "line-width": 1.1 } },
    { id: "services", type: "symbol", source: "services", minzoom: 12, layout: { "icon-image": service(null), "icon-size": by(12, 0.55, 14, 0.85), "icon-padding": 1, "symbol-sort-key": first(null), "text-field": ["step", ["zoom"], "", 14.8, ["get", "n"]], "text-font": FONT, "text-size": 11, "text-offset": [0, 1.1], "text-anchor": "top", "text-optional": true }, paint: { "icon-opacity": reachedOnly(null), "text-color": "#d6d6db", "text-halo-color": GROUND, "text-halo-width": 1.5 } },
    // Gauges with no official flood level: the arrow is where the river is going, white when it is higher than on 99 days of 100.
    { id: "gauges", type: "symbol", source: "gauges", layout: { "icon-image": ["get", "icon"], "icon-size": ["interpolate", ["linear"], ["zoom"], 6, ["match", ["get", "r"], 2, 0.6, 1, 0.52, 0.44], 10, ["match", ["get", "r"], 2, 0.95, 0.8]], "icon-allow-overlap": true, "icon-ignore-placement": true, "symbol-sort-key": ["get", "r"] }, paint: { "icon-opacity": ["step", ["zoom"], 0, 9.6, 1], "icon-opacity-transition": { duration: 900, delay: 0 } } },
    { id: "river-names", type: "symbol", source: "state", filter: ["all", ["==", ["get", "t"], "river"], ["<=", ["get", "s"], 2]], layout: { "symbol-placement": "line", "symbol-spacing": 460, "text-field": ["get", "n"], "text-font": FONT, "text-size": ["match", ["get", "s"], 1, 12.5, 11], "text-letter-spacing": 0.03, "text-offset": [0, -0.95], "text-max-angle": 30 }, paint: { "text-color": "#8a9ea6", "text-opacity": ["step", ["zoom"], 0, 9.6, 1], "text-opacity-transition": { duration: 900, delay: 0 }, "text-halo-color": LAND, "text-halo-width": 1.6 } },
    { id: "gauge-levels", type: "symbol", source: "gauges", minzoom: 8.6, layout: { "text-field": ["get", "said"], "text-font": FONT, "text-size": 11.5, "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 1.05 }, paint: { "text-color": "#b4b4bb", "text-opacity": ["step", ["zoom"], 0, 9.6, 1], "text-opacity-transition": { duration: 900, delay: 0 }, "text-halo-color": LAND, "text-halo-width": 1.6 } },
    { id: "street-names", type: "symbol", source: "streets", minzoom: 13.6, filter: ["!=", ["get", "n"], ""], layout: { "symbol-placement": "line", "symbol-spacing": 340, "text-field": ["get", "n"], "text-font": FONT, "text-size": 11 }, paint: { "text-color": "#a9a9b1", "text-halo-color": GROUND, "text-halo-width": 1.4 } },
  ],
};
