"use client";

import { Map as Chart, Marker, setWorkerUrl, type GeoJSONSource, type StyleSpecification } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { against, ago, metres, signed, speedOf } from "@/lib/format";
import { GRADES, isSpeaking, isStudied, NAMES, outlines, rareOf, type Grade } from "@/lib/risk";
import type { Gauge, Place } from "@/lib/types";

// The engine draws in a worker of its own, which has to be a file of this site.
setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());

type Box = [number, number, number, number];
/** The state, and how far from it the reader can go. */
const HOME: Box = [-57.75, -33.8, -49.6, -27.02], EDGE: Box = [-66, -37, -41.5, -23.5];
const NOTHING = { type: "FeatureCollection" as const, features: [] };
const wide = (far: number, near: number) => ["interpolate", ["exponential", 1.6], ["zoom"], 6, far, 15, near] as never;
const FONT = ["Archivo", "sans-serif"];
/** What is around the state, so that it does not float in the dark. */
const AROUND = { type: "FeatureCollection" as const, features: ([["Argentina", -57.0, -27.75], ["Uruguai", -55.6, -32.4], ["Santa Catarina", -51.2, -26.95], ["Oceano Atlântico", -50.3, -32.1]] as const).map(([n, lon, lat]) => ({ type: "Feature" as const, properties: { n }, geometry: { type: "Point" as const, coordinates: [lon, lat] } })) };
const river = (size: number) => ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], size]] as never;

const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    state: { type: "geojson", data: "/map/state.json" }, around: { type: "geojson", data: AROUND }, streets: { type: "geojson", data: NOTHING }, beds: { type: "geojson", data: "/map/beds.json" },
    flood: { type: "geojson", data: NOTHING }, seen: { type: "geojson", data: NOTHING }, gauges: { type: "geojson", data: NOTHING },
  },
  layers: [
    { id: "ground", type: "background", paint: { "background-color": "#0c1114" } },
    { id: "land", type: "fill", source: "state", filter: ["==", ["get", "t"], "state"], paint: { "fill-color": "#151e23" } },
    { id: "towns", type: "line", source: "state", filter: ["==", ["get", "t"], "town"], maxzoom: 11.5, paint: { "line-color": "#202b31", "line-width": ["interpolate", ["linear"], ["zoom"], 6, 0.5, 9, 1] } },
    { id: "lakes", type: "fill", source: "state", filter: ["==", ["get", "t"], "lake"], paint: { "fill-color": "#1e3641" } },
    { id: "streams", type: "line", source: "state", filter: river(3), paint: { "line-color": "#28414d", "line-width": wide(0.6, 2) } },
    { id: "seen", type: "fill", source: "seen", paint: { "fill-color": "#c9b48a", "fill-opacity": 0.13 } },
    { id: "flood", type: "fill", source: "flood", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#4f8ba3", "fill-opacity": 0.5 } },
    { id: "streets", type: "line", source: "streets", minzoom: 11, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": ["match", ["get", "k"], "main", "#5b6a72", "mid", "#41505a", "#2b373e"], "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 11, ["match", ["get", "k"], "main", 1.2, 0.4], 16, ["match", ["get", "k"], "main", 9, "mid", 7, 5]] } },
    { id: "rivers", type: "line", source: "state", filter: river(2), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#41697b", "line-width": wide(1.1, 4) } },
    { id: "great", type: "line", source: "state", filter: river(1), layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#7fb2c6", "line-width": wide(1.9, 5) } },
    { id: "beds", type: "fill", source: "beds", minzoom: 10, paint: { "fill-color": "#7fb2c6" } },
    { id: "wet", type: "fill", source: "flood", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#5f9fb8", "fill-opacity": 0.22 } },
    { id: "shore", type: "line", source: "flood", filter: ["==", ["get", "l"], "shore"], paint: { "line-color": "#a9d3e2", "line-width": wide(0.4, 1.6) } },
    // Where the study ended the water goes on: no shore there.
    { id: "end", type: "line", source: "flood", filter: ["==", ["get", "l"], "end"], paint: { "line-color": "#a9d3e2", "line-width": 1.4, "line-dasharray": [1, 3], "line-opacity": 0.7 } },
    { id: "seen-edge", type: "line", source: "seen", paint: { "line-color": "#c9b48a", "line-width": 1.2, "line-opacity": 0.75 } },
    // Gauges with no official flood level: hollow on a common day, full when the river is higher than on 99 days of 100.
    { id: "gauges", type: "circle", source: "gauges", paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 6, ["match", ["get", "r"], 2, 3.6, 1, 2.8, 2.2], 10, ["match", ["get", "r"], 2, 6, 5]], "circle-color": ["match", ["get", "r"], 2, "#d8ecf4", 1, "#7fb2c6", "#0c1114"], "circle-stroke-width": ["interpolate", ["linear"], ["zoom"], 6, 1.1, 10, 2], "circle-stroke-color": ["match", ["get", "r"], -1, "#8b7fa6", 2, "#d8ecf4", "#7fb2c6"] } },
    { id: "around", type: "symbol", source: "around", maxzoom: 8, layout: { "text-field": ["get", "n"], "text-font": FONT, "text-size": 13, "text-letter-spacing": 0.08, "text-allow-overlap": true }, paint: { "text-color": "#4d5b63" } },
    { id: "river-names", type: "symbol", source: "state", filter: ["all", ["==", ["get", "t"], "river"], ["<=", ["get", "s"], 2]], minzoom: 6.8, layout: { "symbol-placement": "line", "symbol-spacing": 420, "text-field": ["get", "n"], "text-font": FONT, "text-size": ["match", ["get", "s"], 1, 13, 11.5], "text-offset": [0, -0.8], "text-max-angle": 30 }, paint: { "text-color": "#7fa6b6", "text-halo-color": "#10171b", "text-halo-width": 1.6 } },
    { id: "gauge-levels", type: "symbol", source: "gauges", minzoom: 8.4, layout: { "text-field": ["get", "said"], "text-font": FONT, "text-size": 11.5, "text-variable-anchor": ["left", "right", "top", "bottom"], "text-radial-offset": 0.8 }, paint: { "text-color": "#9fc1ce", "text-halo-color": "#10171b", "text-halo-width": 1.6 } },
    { id: "street-names", type: "symbol", source: "streets", minzoom: 13.6, filter: ["!=", ["get", "n"], ""], layout: { "symbol-placement": "line", "symbol-spacing": 340, "text-field": ["get", "n"], "text-font": FONT, "text-size": 11 }, paint: { "text-color": "#aab6bc", "text-halo-color": "#0c1114", "text-halo-width": 1.4 } },
  ],
};

/** Files are asked once. A level that is not there yet never clears the one on screen. */
const kept = new Map<string, Promise<GeoJSON.GeoJSON>>();
const file = (path: string) => {
  if (!kept.has(path)) kept.set(path, fetch(`/map/${path}.json`).then((r) => { if (!r.ok) throw new Error(path); return r.json(); }).catch((e) => { kept.delete(path); throw e; }));
  return kept.get(path)!;
};

export type Pin = { place: Place; grade: Grade; /** The level, as it is written. */ level: string };
type Props = { pins: Pin[]; gauges: Gauge[]; now: number; /** Shows what the satellites saw in May 2024 even where there is a drawn level. */ seen: boolean; chosen: string | null; cm: number | null; /** What the water on the map is: now, forecast, tried or of an old flood. */ told: string; lit: string | null; onChoose: (slug: string | null) => void; onLit: (slug: string | null) => void };
type Side = "right" | "left" | "above" | "below" | "none";

/** A side for each name, so that none covers another one or a mark. The worst places choose first, and a warned one may cover the
 * mark of a calm one; who finds no room is a mark alone. */
function arrange(map: Chart, order: { slug: string; lon: number; lat: number; width: number; height: number; hot: boolean }[], unit: number): Record<string, Side> {
  const at = order.map((p) => map.project([p.lon, p.lat])), taken: Box[] = [], out: Record<string, Side> = {}, dot = 8 * unit, off = 13 * unit, { clientWidth: w, clientHeight: h } = map.getContainer();
  const clear = ([l, t, r, b]: Box) => l > 0 && t > 0 && r < w && b < h && taken.every((o) => r < o[0] || l > o[2] || b < o[1] || t > o[3]);
  const marks = at.map(({ x, y }): Box => [x - dot, y - dot, x + dot, y + dot]);
  order.forEach((p, i) => {
    const { x, y } = at[i], half = p.height / 2, boxes: [Side, Box][] = [["right", [x + off, y - half, x + off + p.width, y + half]], ["left", [x - off - p.width, y - half, x - off, y + half]], ["above", [x - p.width / 2, y - off - p.height, x + p.width / 2, y - off]], ["below", [x - p.width / 2, y + off, x + p.width / 2, y + off + p.height]]];
    const free = boxes.find(([, box]) => clear(box) && marks.every((m, j) => j === i || (p.hot && !order[j].hot) || box[2] < m[0] || box[0] > m[2] || box[3] < m[1] || box[1] > m[3]));
    out[p.slug] = free?.[0] ?? "none";
    if (free) taken.push(free[1]);
  });
  return out;
}

export function StateMap({ pins, gauges, now, seen, chosen, cm, told, lit, onChoose, onLit }: Props) {
  const box = useRef<HTMLDivElement>(null), map = useRef<Chart | null>(null), [ready, setReady] = useState(false), [failed, setFailed] = useState(false), [sides, setSides] = useState<Record<string, Side>>({}), [over, setOver] = useState<{ code: string; x: number; y: number; left: boolean } | null>(null);
  const [holders, setHolders] = useState<Record<string, HTMLElement>>({}), choose = useRef(onChoose), order = useRef<string[]>([]), hot = useRef(new Set<string>()), [far, setFar] = useState(true);
  useEffect(() => { choose.current = onChoose; });
  const spots = useRef(pins.map(({ place }) => ({ slug: place.slug, lon: place.lon, lat: place.lat })));

  useEffect(() => {
    let made: Chart, frame = 0;
    try {
      made = new Chart({ container: box.current!, style: STYLE, bounds: HOME, fitBoundsOptions: { padding: 18 }, maxBounds: EDGE, maxZoom: 16.5, dragRotate: false, touchPitch: false, pitchWithRotate: false, attributionControl: false, fadeDuration: 0 });
    } catch { queueMicrotask(() => setFailed(true)); return; }
    made.touchZoomRotate.disableRotation(); made.keyboard.disableRotation();
    made.on("load", () => setReady(true));
    // A click on the land, not a drag: the choice is cleared. Pins keep their own clicks.
    made.on("click", () => choose.current(null));
    const all: Record<string, HTMLElement> = {};
    for (const { slug, lon, lat } of spots.current) { all[slug] = document.createElement("div"); new Marker({ element: all[slug], anchor: "center" }).setLngLat([lon, lat]).addTo(made); }
    const place = () => {
      frame = 0;
      const unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16, rows = [...spots.current].sort((a, b) => order.current.indexOf(a.slug) - order.current.indexOf(b.slug)).map((s) => { const text = all[s.slug].querySelector<HTMLElement>(".said"); return { ...s, hot: hot.current.has(s.slug), width: text?.offsetWidth ?? 0, height: text?.offsetHeight ?? 0 }; });
      const next = arrange(made, rows, unit);
      setFar(made.getZoom() < 7.8);
      setSides((old) => (rows.every((r) => old[r.slug] === next[r.slug]) ? old : next));
    };
    const soon = () => { frame ||= requestAnimationFrame(place); };
    made.on("move", soon); made.on("resize", soon); box.current!.addEventListener("arrange", soon);
    made.on("mousemove", "gauges", (e) => { const f = e.features?.[0]; if (f) setOver({ code: f.properties.code, x: e.point.x, y: e.point.y, left: e.point.x > made.getContainer().clientWidth * 0.6 }); });
    made.on("mouseleave", "gauges", () => setOver(null)); made.on("movestart", () => setOver(null));
    map.current = made; queueMicrotask(() => setHolders(all));
    return () => { map.current = null; cancelAnimationFrame(frame); setReady(false); made.remove(); };
  }, []);

  // The names find their places again when a level or a warning changes.
  useEffect(() => {
    order.current = [...pins].sort((a, b) => Number(b.place.slug === chosen) - Number(a.place.slug === chosen) || GRADES.indexOf(a.grade) - GRADES.indexOf(b.grade)).map((p) => p.place.slug);
    hot.current = new Set(pins.filter((p) => ["flood", "alarm", "attention"].includes(p.grade)).map((p) => p.place.slug));
    box.current?.dispatchEvent(new Event("arrange"));
  }, [pins, chosen, holders, ready]);

  const own = useMemo(() => new Set(pins.map((p) => p.place.gauge)), [pins]);
  useEffect(() => {
    if (!map.current || !ready) return;
    const features = gauges.filter((g) => !own.has(g.code)).map((g) => ({ type: "Feature" as const, properties: { code: g.code, r: isSpeaking(g, now) ? rareOf(g) : -1, said: isSpeaking(g, now) && g.marks ? signed(g.last![1] - g.marks[0]) : "" }, geometry: { type: "Point" as const, coordinates: [g.lon, g.lat] } }));
    (map.current.getSource("gauges") as GeoJSONSource).setData({ type: "FeatureCollection", features });
  }, [gauges, own, now, ready]);

  const place = useMemo(() => pins.find((p) => p.place.slug === chosen)?.place ?? null, [pins, chosen]), slug = place?.slug;
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches, duration = still ? 0 : 1100;
    if (!place) { m.fitBounds(HOME, { padding: 18, duration }); return; }
    if (!isStudied(place)) {
      // The place and the gauges its forecast hears, so that the water that comes is in sight.
      const spots = [place, ...gauges.filter((g) => place.feeds.includes(g.code))], x = spots.map((s) => s.lon), y = spots.map((s) => s.lat);
      m.fitBounds([Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)], { padding: { top: 90, bottom: 90, left: 150, right: 170 }, maxZoom: 9.3, duration });
      (m.getSource("streets") as GeoJSONSource).setData(NOTHING);
      return;
    }
    m.flyTo({ center: [place.lon, place.lat], zoom: place.slug === "nova-palmira" ? 12.5 : 13.1, duration, essential: false });
    let live = true;
    const put = (source: string, path: string) => file(path).then((data) => { if (live) (m.getSource(source) as GeoJSONSource).setData(data); }, () => { if (live) (m.getSource(source) as GeoJSONSource).setData(NOTHING); });
    put("streets", `${place.slug}/streets`);
    return () => { live = false; };
    // The place itself changes with every new reading; the map only moves when another one is chosen.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, ready]);

  const sight = place && isStudied(place) && place.slug !== "nova-palmira" && (seen || !outlines(place).length) ? `${place.slug}/2024` : null;
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const source = m.getSource("seen") as GeoJSONSource;
    if (!sight) { source.setData(NOTHING); return; }
    let live = true;
    file(sight).then((data) => { if (live) source.setData(data); }, () => { if (live) source.setData(NOTHING); });
    return () => { live = false; };
  }, [sight, ready]);

  // The next drawn level up: a map that shows too little water would be the dangerous mistake.
  const drawn = place && cm !== null ? outlines(place) : [], level = drawn.length && cm! >= drawn[0] ? (drawn.find((l) => l >= cm!) ?? drawn.at(-1)!) : null;
  const wet = place && level ? `${place.slug}/${level}` : null;
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const flood = m.getSource("flood") as GeoJSONSource;
    if (!wet) { flood.setData(NOTHING); return; }
    let live = true;
    file(wet).then((data) => { if (live) flood.setData(data); }, () => {});
    return () => { live = false; };
  }, [wet, ready]);

  const hovered = over && gauges.find((g) => g.code === over.code), helps = hovered ? pins.filter((p) => p.place.feeds.includes(hovered.code)).map((p) => p.place.name).slice(0, 4) : [];
  return (
    <div className={`map ${far ? "far-off" : ""}`}>
      <div ref={box} className="ground" />
      {failed && <p className="nomap">Este navegador não conseguiu abrir o mapa. A lista ao lado e os números continuam valendo.</p>}
      {pins.map(({ place: p, grade, level: said }) => holders[p.slug] && createPortal(
        <button
          type="button" className={`pin ${grade} at-${sides[p.slug] ?? "none"} ${chosen === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`}
          aria-label={`${p.name}: ${NAMES[grade]}, ${said}`} aria-pressed={chosen === p.slug}
          onClick={(e) => { e.stopPropagation(); onChoose(p.slug); }} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)} onFocus={() => onLit(p.slug)} onBlur={() => onLit(null)}
        >
          <i /><span className="said"><b>{p.name}</b><em>{said}</em></span>
        </button>, holders[p.slug], p.slug))}
      {hovered && over && (
        <div className={`about ${over.left ? "left" : ""}`} style={{ left: over.x, top: over.y }}>
          <b>{hovered.name}</b><span>{hovered.river}, {hovered.town}</span>
          <em>{hovered.last ? `${hovered.marks ? against(hovered.last[1] - hovered.marks[0]) : metres(hovered.last[1])}, ${isSpeaking(hovered, now) && hovered.speed !== null ? speedOf(hovered.speed) : ago(now - hovered.last[0])}` : "sem leitura"}</em>
          {hovered.last && <span>{metres(hovered.last[1])} na régua</span>}
          {isSpeaking(hovered, now) && <span>{["Nível comum para esta régua", `Mais alto que em 90% das leituras desde ${hovered.since}`, `Mais alto que em 99% das leituras desde ${hovered.since}`][rareOf(hovered)]}</span>}
          {helps.length > 0 && <span>Ajuda a prever {helps.join(", ")}</span>}
        </div>
      )}
      <div className="zoom">
        <button type="button" aria-label="Aproximar" onClick={() => map.current?.zoomIn()}>+</button>
        <button type="button" aria-label="Afastar" onClick={() => map.current?.zoomOut()}>−</button>
        <button type="button" aria-label="Ver o estado todo" onClick={() => { onChoose(null); map.current?.fitBounds(HOME, { padding: 18 }); }}>⤢</button>
      </div>
      <div className="keys">
        {level && <p><i className="water" />{told}. No pontilhado o estudo oficial acaba, a água não.</p>}
        {sight && <p><i className="sight" />Onde os satélites viram água em maio de 2024</p>}
        {gauges.length > 0 && !place && <><p><i className="gauge-key" />Régua sem nível de inundação definido</p><p><i className="gauge-key rare" />A mesma, com o rio muito acima do comum</p>{gauges.some((g) => !isSpeaking(g, now)) && <p><i className="gauge-key mute" />Sem leitura agora</p>}</>}
        {gauges.length > 0 && !far && !level && <p>+2,00 m: quanto a régua está acima do nível comum dela</p>}
        <p className="credit">Ruas e rios: OpenStreetMap. Alagamento: SGB e IPH-UFRGS.</p>
      </div>
    </div>
  );
}
