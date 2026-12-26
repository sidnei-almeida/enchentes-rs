import type { ExpressionSpecification, StyleSpecification } from "maplibre-gl";
import type { Grade } from "./risk";

export const NOTHING = { type: "FeatureCollection" as const, features: [] };
const wide = (far: number, near: number) => ["interpolate", ["exponential", 1.6], ["zoom"], 6, far, 15, near] as never;
const FONT = ["Archivo", "sans-serif"];
/** What is around the state, so that it does not float in the dark. */
const AROUND = { type: "FeatureCollection" as const, features: ([["Argentina", -57.4, -27.75], ["Uruguai", -55.6, -32.6], ["Santa Catarina", -51.2, -26.95], ["Oceano Atlântico", -50.3, -32.1]] as const).map(([n, lon, lat]) => ({ type: "Feature" as const, properties: { n }, geometry: { type: "Point" as const, coordinates: [lon, lat] } })) };
const river = (size: number) => ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], size]] as never;
const empty = { type: "geojson" as const, data: NOTHING };
const polygon = ["==", ["geometry-type"], "Polygon"] as never;

/** Buildings: dark while dry, warm when the water gets there, deep red when the river has gone two metres past them, sand when the forecast gets there. */
export const built = (cm: number | null, next: number | null = null): ExpressionSpecification => (cm === null && next === null ? ["literal", "#2c3a42"] : ["case", ["==", ["get", "l"], 0], "#2c3a42", ["<=", ["get", "l"], (cm ?? -1) - 200], "#d8453a", ["<=", ["get", "l"], cm ?? -1], "#ff9c87", ["<=", ["get", "l"], next ?? -1], "#d9b56a", "#3a4a53"]) as ExpressionSpecification;
export const WARM: Partial<Record<Grade, string>> = { flood: "#e5483a", alarm: "rgba(229, 72, 58, 0.5)", attention: "rgba(239, 138, 69, 0.6)" };
/** The municipalities that have a warning, in its colour. */
export const calling = (all: [string, Grade][]): ExpressionSpecification => (all.length ? ["match", ["get", "s"], ...all.flatMap(([slug, grade]) => [slug, WARM[grade] ?? "rgba(0,0,0,0)"]), "rgba(0,0,0,0)"] : ["literal", "rgba(0,0,0,0)"]) as ExpressionSpecification;
export const service = (cm: number | null): ExpressionSpecification => ["concat", ["get", "k"], ["case", ["all", [">", ["get", "l"], 0], ["<=", ["get", "l"], cm ?? -1]], "1", "0"]];

export const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    state: { type: "geojson", data: "/map/state.json" }, around: { type: "geojson", data: AROUND }, beds: { type: "geojson", data: "/map/beds.json", tolerance: 0.2 },
    limits: { type: "geojson", data: "/map/limits.json" }, streets: empty, now: empty, flood: empty, deep: empty, ran: empty, built: empty, services: empty, gauges: empty,
  },
  layers: [
    { id: "ground", type: "background", paint: { "background-color": "#0a0f12" } },
    { id: "land", type: "fill", source: "state", filter: ["==", ["get", "t"], "state"], paint: { "fill-color": "#141d22" } },
    { id: "towns", type: "line", source: "state", filter: ["==", ["get", "t"], "town"], maxzoom: 11.5, paint: { "line-color": "#1e292f", "line-width": ["interpolate", ["linear"], ["zoom"], 6, 0.5, 9, 1] } },
    { id: "edge", type: "line", source: "state", filter: ["==", ["get", "t"], "state"], maxzoom: 11.5, paint: { "line-color": "#3a4b54", "line-width": 1.2 } },
    // Seen from far a municipality says its warning; from close the water does.
    { id: "called", type: "fill", source: "limits", maxzoom: 11.5, paint: { "fill-color": calling([]), "fill-opacity": ["interpolate", ["linear"], ["zoom"], 6, 0.34, 9, 0.24, 11.5, 0] } },
    { id: "own", type: "fill", source: "limits", filter: ["==", ["get", "s"], ""], paint: { "fill-color": "#dfe8ec", "fill-opacity": 0.06 } },
    { id: "lakes", type: "fill", source: "state", filter: ["==", ["get", "t"], "lake"], paint: { "fill-color": "#1e3641" } },
    { id: "streams", type: "line", source: "state", filter: river(3), paint: { "line-color": "#28414d", "line-width": wide(0.6, 2) } },
    { id: "ran", type: "fill", source: "ran", filter: polygon, paint: { "fill-color": "#c9b48a", "fill-opacity": 0.16 } },
    { id: "now", type: "fill", source: "now", minzoom: 8, filter: polygon, paint: { "fill-color": "#3f8099", "fill-opacity": 0.75 } },
    { id: "flood", type: "fill", source: "flood", filter: polygon, paint: { "fill-color": "#3f8099", "fill-opacity": 0.62 } },
    { id: "deep", type: "fill", source: "deep", filter: polygon, paint: { "fill-color": "#1d5f80", "fill-opacity": 0.6 } },
    { id: "streets", type: "line", source: "streets", minzoom: 11, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": ["match", ["get", "k"], "main", "#5b6a72", "mid", "#41505a", "#2b373e"], "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 11, ["match", ["get", "k"], "main", 1.2, 0.4], 16, ["match", ["get", "k"], "main", 9, "mid", 7, 5]] } },
    { id: "rivers", type: "line", source: "state", filter: river(2), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#37606f", "line-width": wide(1.2, 4) } },
    { id: "great", type: "line", source: "state", filter: river(1), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#4d8ea6", "line-width": wide(2.4, 5) } },
    { id: "beds", type: "fill", source: "beds", minzoom: 10, paint: { "fill-color": "#4d8ea6" } },
    { id: "wet", type: "fill", source: "flood", filter: polygon, paint: { "fill-color": "#4a93ae", "fill-opacity": 0.24 } },
    { id: "called-edge", type: "line", source: "limits", layout: { "line-join": "round" }, paint: { "line-color": calling([]), "line-width": ["interpolate", ["linear"], ["zoom"], 6, 1.1, 12, 1.8], "line-opacity": 0.9 } },
    { id: "own-edge", type: "line", source: "limits", filter: ["==", ["get", "s"], ""], layout: { "line-join": "round" }, paint: { "line-color": "#e7ecee", "line-width": ["interpolate", ["linear"], ["zoom"], 6, 1.8, 12, 2.6] } },
    { id: "built", type: "fill", source: "built", minzoom: 11.2, paint: { "fill-color": built(null), "fill-opacity": ["interpolate", ["linear"], ["zoom"], 11.2, 0, 12.2, 1] } },
    { id: "shore", type: "line", source: "flood", filter: ["==", ["get", "l"], "shore"], paint: { "line-color": "#b9e0ee", "line-width": wide(0.4, 1.8) } },
    // Where the study ended the water goes on, and where the terrain drew it the edge is not exact: neither gets a firm shore.
    { id: "end", type: "line", source: "flood", filter: ["==", ["get", "l"], "end"], paint: { "line-color": "#a9d3e2", "line-width": 1.4, "line-dasharray": [1, 3], "line-opacity": 0.7 } },
    { id: "guess", type: "line", source: "flood", filter: ["==", ["get", "l"], "guess"], paint: { "line-color": "#b9e0ee", "line-width": 1.2, "line-dasharray": [3, 2], "line-opacity": 0.8 } },
    { id: "ran-edge", type: "line", source: "ran", filter: ["any", polygon, ["==", ["get", "l"], "shore"]] as never, paint: { "line-color": "#d8c194", "line-width": 1.4, "line-opacity": 0.85 } },
    { id: "services", type: "symbol", source: "services", minzoom: 12, layout: { "icon-image": service(null), "icon-size": ["interpolate", ["linear"], ["zoom"], 12, 0.6, 14, 0.95], "icon-allow-overlap": true, "text-field": ["step", ["zoom"], "", 14.4, ["get", "n"]], "text-font": FONT, "text-size": 11, "text-offset": [0, 1.2], "text-anchor": "top", "text-optional": true }, paint: { "text-color": "#d5dde1", "text-halo-color": "#0c1114", "text-halo-width": 1.5 } },
    // Gauges with no official flood level: the arrow is where the river is going, white when it is higher than on 99 days of 100.
    { id: "gauges", type: "symbol", source: "gauges", layout: { "icon-image": ["get", "icon"], "icon-size": ["interpolate", ["linear"], ["zoom"], 6, ["match", ["get", "r"], 2, 0.62, 1, 0.52, 0.42], 10, ["match", ["get", "r"], 2, 1, 0.85]], "icon-allow-overlap": true, "icon-ignore-placement": true, "symbol-sort-key": ["get", "r"] } },
    { id: "around", type: "symbol", source: "around", maxzoom: 8, layout: { "text-field": ["get", "n"], "text-font": FONT, "text-size": 13, "text-letter-spacing": 0.08, "text-allow-overlap": true }, paint: { "text-color": "#465158" } },
    { id: "river-names", type: "symbol", source: "state", filter: ["all", ["==", ["get", "t"], "river"], ["<=", ["get", "s"], 2]], minzoom: 7.4, layout: { "symbol-placement": "line", "symbol-spacing": 460, "text-field": ["get", "n"], "text-font": FONT, "text-size": ["match", ["get", "s"], 1, 12.5, 11], "text-letter-spacing": 0.04, "text-offset": [0, -0.9], "text-max-angle": 30 }, paint: { "text-color": "#6d9caf", "text-halo-color": "#0f161a", "text-halo-width": 1.6 } },
    { id: "gauge-levels", type: "symbol", source: "gauges", minzoom: 8.6, layout: { "text-field": ["get", "said"], "text-font": FONT, "text-size": 11.5, "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 1.05 }, paint: { "text-color": "#9fc1ce", "text-halo-color": "#10171b", "text-halo-width": 1.6 } },
    { id: "street-names", type: "symbol", source: "streets", minzoom: 13.6, filter: ["!=", ["get", "n"], ""], layout: { "symbol-placement": "line", "symbol-spacing": 340, "text-field": ["get", "n"], "text-font": FONT, "text-size": 11 }, paint: { "text-color": "#aab6bc", "text-halo-color": "#0c1114", "text-halo-width": 1.4 } },
  ],
};
