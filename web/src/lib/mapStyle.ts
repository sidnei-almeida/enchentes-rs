import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";
import type { Grade } from "./risk";
import { UNDER } from "./water";

export const NOTHING = { type: "FeatureCollection" as const, features: [] };
const wide = (far: number, near: number) => ["interpolate", ["exponential", 1.6], ["zoom"], 6, far, 15, near] as never;
const FONT = ["Geist", "sans-serif"];
const river = (size: number) => ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], size]] as never;
const empty = { type: "geojson" as const, data: NOTHING };
const polygon = ["==", ["geometry-type"], "Polygon"] as never;
const by = (...stops: number[]) => ["interpolate", ["linear"], ["zoom"], ...stops] as never;
const GROUND = "#000000", LAND = "#101010";

/** Buildings: graphite while dry. Wet, they tell how deep the water is there: pale where it is arriving, darker the deeper it gets. */
export const DEPTHS: [number, string][] = [[0, "#ffe9df"], [60, "#f4b3a0"], [150, "#e07a69"], [300, "#c44f46"], [600, "#9c3a37"]];
export const built = (cm: number | null, next: number | null = null): ExpressionSpecification => (cm === null && next === null ? ["literal", "#2e2e33"] : ["case", ["==", ["get", "l"], 0], "#2e2e33", ["<=", ["get", "l"], cm ?? -1], ["interpolate", ["linear"], ["-", cm ?? 0, ["get", "l"]], ...DEPTHS.flat()], ["<=", ["get", "l"], next ?? -1], "#9c8782", "#36363c"]) as ExpressionSpecification;
export const WARM: Partial<Record<Grade, string>> = { flood: "#d71921", alarm: "rgba(215, 25, 33, 0.55)", attention: "rgba(240, 145, 47, 0.6)" };
/** The municipalities that have a warning, in its colour. */
export const calling = (all: [string, Grade][]): ExpressionSpecification => (all.length ? ["match", ["get", "s"], ...all.flatMap(([slug, grade]) => [slug, WARM[grade] ?? "rgba(0,0,0,0)"]), "rgba(0,0,0,0)"] : ["literal", "rgba(0,0,0,0)"]) as ExpressionSpecification;
/** From far only what the water has reached is on the map; the rest comes close to the streets. */
export const reachedOnly = (cm: number | null): ExpressionSpecification => ["step", ["zoom"], ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], 1, 0], 14, 1] as ExpressionSpecification;
export const service = (cm: number | null): ExpressionSpecification => ["concat", ["get", "k"], ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], "1", "0"]];
export const of = (slug: string | null) => ["==", ["get", "s"], slug ?? ""] as never;

/** The land from far: a panel of lights, or quiet and dark while the rivers run over it. */
const LANDS = {
  land: ["fill-color", ["interpolate", ["linear"], ["zoom"], 7, "#3b3b3b", 9.4, LAND], ["interpolate", ["linear"], ["zoom"], 7, "#141414", 9.4, LAND]], places: ["fill-opacity", by(6.4, 0.2, 9.4, 0.02, UNDER, 0), by(6.4, 0.05, 9.4, 0.02, UNDER, 0)],
  called: ["fill-opacity", by(6.4, 0.85, 9, 0.3, UNDER, 0), by(6.4, 0.42, 9, 0.3, UNDER, 0)], towns: ["line-color", ["interpolate", ["linear"], ["zoom"], 7.4, "#0a0a0a", 9, "#2b2b2b"], "#2b2b2b"], edge: ["line-color", ["interpolate", ["linear"], ["zoom"], 7, "#3b3b3b", 8.4, "#5a5a5a"], "#5a5a5a"],
} as const;
export const lands = (quiet: boolean) => Object.entries(LANDS).map(([layer, [paint, lit, dark]]) => [layer, paint, quiet ? dark : lit] as [string, "fill-color", never]);

/** The water that the map draws by itself where the moving water cannot run. */
export const STILL = ["streams", "rivers", "great", "beds", "now", "flood", "deep", "shore", "end", "guess"];
/** What belongs to the rivers: on the whole state only when the reader asks for them. */
export const ALONG = ["river-names", "gauges", "gauge-levels"];

export const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    state: { type: "geojson", data: "/map/state.json" }, beds: { type: "geojson", data: "/map/beds.json", tolerance: 0.2 },
    limits: { type: "geojson", data: "/map/limits.json" }, veil: empty, streets: empty, now: empty, flood: empty, deep: empty, ran: empty, built: empty, services: empty, gauges: empty,
  },
  layers: [
    // From close the land is the page behind the map, so that the moving water can lie between it and the streets.
    { id: "ground", type: "background", paint: { "background-color": ["interpolate", ["linear"], ["zoom"], 9.2, GROUND, UNDER - 0.1, LAND], "background-opacity": ["step", ["zoom"], 1, UNDER, 0] } },
    { id: "land", type: "fill", source: "state", filter: ["==", ["get", "t"], "state"], maxzoom: UNDER, paint: { "fill-color-transition": { duration: 700, delay: 0 }, "fill-color": ["interpolate", ["linear"], ["zoom"], 7, "#3b3b3b", 9.4, LAND], "fill-antialias": false } },
    { id: "places", type: "fill", source: "limits", paint: { "fill-color": "#ffffff", "fill-opacity-transition": { duration: 700, delay: 0 }, "fill-opacity": by(6.4, 0.2, 9.4, 0.02, UNDER, 0) } },
    { id: "lakes", type: "fill", source: "state", filter: ["==", ["get", "t"], "lake"], paint: { "fill-color": ["interpolate", ["linear"], ["zoom"], 7, "#1a2a31", 9.4, "#12191c"], "fill-opacity": by(9.5, 1, UNDER, 0.55) } },
    { id: "called", type: "fill", source: "limits", maxzoom: UNDER, paint: { "fill-color": calling([]), "fill-opacity-transition": { duration: 700, delay: 0 }, "fill-opacity": by(6.4, 0.85, 9, 0.3, UNDER, 0) } },
    { id: "towns", type: "line", source: "state", filter: ["==", ["get", "t"], "town"], maxzoom: 11.5, paint: { "line-color-transition": { duration: 700, delay: 0 }, "line-color": ["interpolate", ["linear"], ["zoom"], 7.4, "#0a0a0a", 9, "#2b2b2b"], "line-width": by(6, 0.9, 9, 1.1, 13, 1.4) } },
    { id: "edge", type: "line", source: "state", filter: ["==", ["get", "t"], "state"], maxzoom: 11.5, layout: { "line-join": "round" }, paint: { "line-color-transition": { duration: 700, delay: 0 }, "line-color": ["interpolate", ["linear"], ["zoom"], 7, "#3b3b3b", 8.4, "#5a5a5a"], "line-width": 1.2 } },
    { id: "streams", type: "line", source: "state", filter: river(3), paint: { "line-color": "#192226", "line-width": wide(0.6, 2) } },
    { id: "ran", type: "fill", source: "ran", filter: polygon, paint: { "fill-color": "#d9c48f", "fill-opacity": 0.13 } },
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
    { id: "guess", type: "line", source: "flood", filter: ["==", ["get", "l"], "guess"], paint: { "line-color": "#839aa3", "line-width": 1.2, "line-dasharray": [3, 2], "line-opacity": 0.8 } },
    { id: "ran-edge", type: "line", source: "ran", filter: ["any", polygon, ["==", ["get", "l"], "shore"]] as never, paint: { "line-color": "#d9c48f", "line-width": 1.3, "line-opacity": 0.85 } },
    // The chosen municipality stays in the light and the rest of the map goes dark.
    { id: "veil", type: "fill", source: "veil", filter: polygon, paint: { "fill-color": GROUND, "fill-opacity": by(7, 0.45, 10, 0.66), "fill-antialias": false } },
    { id: "called-edge", type: "line", source: "limits", maxzoom: 11.8, layout: { "line-join": "round" }, paint: { "line-color": calling([]), "line-width": by(6, 0.8, 11, 1.3), "line-opacity": by(10.5, 0.8, 11.8, 0) } },
    { id: "lit-edge", type: "line", source: "limits", maxzoom: UNDER, filter: of(null), layout: { "line-join": "round" }, paint: { "line-color": "#c9c9cf", "line-width": by(6, 1.2, 12, 1.6) } },
    { id: "own-land", type: "line", source: "veil", minzoom: UNDER, filter: ["==", ["get", "l"], "edge"], layout: { "line-join": "round" }, paint: { "line-color": "#f4f4f5", "line-width": 1.5, "line-opacity": 0.85 } },
    { id: "own-edge", type: "line", source: "limits", maxzoom: UNDER, filter: of(null), layout: { "line-join": "round" }, paint: { "line-color": "#f4f4f5", "line-width": 1.6 } },
    { id: "services", type: "symbol", source: "services", minzoom: 12, layout: { "icon-image": service(null), "icon-size": by(12, 0.55, 14, 0.9), "icon-allow-overlap": true, "text-field": ["step", ["zoom"], "", 14.4, ["get", "n"]], "text-font": FONT, "text-size": 11, "text-offset": [0, 1.1], "text-anchor": "top", "text-optional": true }, paint: { "icon-opacity": reachedOnly(null), "text-color": "#d6d6db", "text-halo-color": GROUND, "text-halo-width": 1.5 } },
    // Gauges with no official flood level: the arrow is where the river is going, white when it is higher than on 99 days of 100.
    { id: "gauges", type: "symbol", source: "gauges", layout: { "icon-image": ["get", "icon"], "icon-size": ["interpolate", ["linear"], ["zoom"], 6, ["match", ["get", "r"], 2, 0.6, 1, 0.52, 0.44], 10, ["match", ["get", "r"], 2, 0.95, 0.8]], "icon-allow-overlap": true, "icon-ignore-placement": true, "symbol-sort-key": ["get", "r"] }, paint: { "icon-opacity": ["step", ["zoom"], 0, 9.6, 1], "icon-opacity-transition": { duration: 900, delay: 0 } } },
    { id: "river-names", type: "symbol", source: "state", filter: ["all", ["==", ["get", "t"], "river"], ["<=", ["get", "s"], 2]], layout: { "symbol-placement": "line", "symbol-spacing": 460, "text-field": ["get", "n"], "text-font": FONT, "text-size": ["match", ["get", "s"], 1, 12.5, 11], "text-letter-spacing": 0.03, "text-offset": [0, -0.95], "text-max-angle": 30 }, paint: { "text-color": "#8a9ea6", "text-opacity": ["step", ["zoom"], 0, 9.6, 1], "text-opacity-transition": { duration: 900, delay: 0 }, "text-halo-color": LAND, "text-halo-width": 1.6 } },
    { id: "gauge-levels", type: "symbol", source: "gauges", minzoom: 8.6, layout: { "text-field": ["get", "said"], "text-font": FONT, "text-size": 11.5, "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 1.05 }, paint: { "text-color": "#b4b4bb", "text-opacity": ["step", ["zoom"], 0, 9.6, 1], "text-opacity-transition": { duration: 900, delay: 0 }, "text-halo-color": LAND, "text-halo-width": 1.6 } },
    { id: "street-names", type: "symbol", source: "streets", minzoom: 13.6, filter: ["!=", ["get", "n"], ""], layout: { "symbol-placement": "line", "symbol-spacing": 340, "text-field": ["get", "n"], "text-font": FONT, "text-size": 11 }, paint: { "text-color": "#a9a9b1", "text-halo-color": GROUND, "text-halo-width": 1.4 } },
  ],
};
