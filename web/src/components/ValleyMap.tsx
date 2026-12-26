"use client";

import { Map as Chart, Marker, setWorkerUrl, type GeoJSONSource, type StyleSpecification } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ago, metres, rate, speedOf } from "@/lib/format";
import { NAMES, outlines, type Aid, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";

// The engine draws in a worker of its own, which has to be a file of this site.
setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());

type Box = [number, number, number, number];
/** The two valleys, and how far from them the reader can go. */
const HOME: Box = [-52.35, -29.92, -50.65, -28.72], EDGE: Box = [-54.2, -31, -48.6, -27.4];
/** Where the name goes, so that neighbours never cover each other. */
const LEFT = new Set(["mucum", "lajeado", "montenegro", "sao-sebastiao-do-cai", "86560000", "86780000", "87168000", "87165001"]);
const NOTHING = { type: "FeatureCollection" as const, features: [] };
const wide = (far: number, near: number) => ["interpolate", ["exponential", 1.6], ["zoom"], 8, far, 15, near] as never;

const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    valleys: { type: "geojson", data: "/map/valleys.json" }, streets: { type: "geojson", data: NOTHING }, beds: { type: "geojson", data: "/map/beds.json" },
    flood: { type: "geojson", data: NOTHING }, seen: { type: "geojson", data: NOTHING },
  },
  layers: [
    { id: "ground", type: "background", paint: { "background-color": "#0c1114" } },
    { id: "towns", type: "line", source: "valleys", filter: ["==", ["get", "t"], "town"], maxzoom: 11.5, paint: { "line-color": "#1d272d", "line-width": 1 } },
    { id: "streams", type: "line", source: "valleys", filter: ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], 3]], paint: { "line-color": "#22343d", "line-width": wide(0.7, 2) } },
    { id: "seen", type: "fill", source: "seen", paint: { "fill-color": "#c9b48a", "fill-opacity": 0.13 } },
    { id: "flood", type: "fill", source: "flood", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#4f8ba3", "fill-opacity": 0.5 } },
    { id: "streets", type: "line", source: "streets", minzoom: 11, layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": ["match", ["get", "k"], "main", "#5b6a72", "mid", "#41505a", "#2b373e"], "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], 11, ["match", ["get", "k"], "main", 1.2, 0.4], 16, ["match", ["get", "k"], "main", 9, "mid", 7, 5]] } },
    { id: "rivers", type: "line", source: "valleys", filter: ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], 2]], layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#36586a", "line-width": wide(1.3, 4) } },
    { id: "great", type: "line", source: "valleys", filter: ["all", ["==", ["get", "t"], "river"], ["==", ["get", "s"], 1]], layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#7fb2c6", "line-width": wide(2.4, 5) } },
    { id: "beds", type: "fill", source: "beds", minzoom: 10, paint: { "fill-color": "#7fb2c6" } },
    { id: "wet", type: "fill", source: "flood", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#5f9fb8", "fill-opacity": 0.22 } },
    { id: "shore", type: "line", source: "flood", filter: ["==", ["get", "l"], "shore"], paint: { "line-color": "#a9d3e2", "line-width": wide(0.6, 1.6) } },
    // Where the study ended the water goes on: no shore there.
    { id: "end", type: "line", source: "flood", filter: ["==", ["get", "l"], "end"], paint: { "line-color": "#a9d3e2", "line-width": 1.4, "line-dasharray": [1, 3], "line-opacity": 0.7 } },
    { id: "seen-edge", type: "line", source: "seen", paint: { "line-color": "#c9b48a", "line-width": 1.2, "line-opacity": 0.75 } },
    { id: "river-names", type: "symbol", source: "valleys", filter: ["==", ["get", "t"], "name"], minzoom: 8.2, maxzoom: 12, layout: { "text-field": ["get", "n"], "text-font": ["Archivo", "sans-serif"], "text-size": ["match", ["get", "s"], 1, 13, 11.5], "text-anchor": "right" }, paint: { "text-color": "#6f97a8", "text-halo-color": "#0c1114", "text-halo-width": 1.4 } },
    { id: "street-names", type: "symbol", source: "streets", minzoom: 13.6, filter: ["!=", ["get", "n"], ""], layout: { "symbol-placement": "line", "symbol-spacing": 340, "text-field": ["get", "n"], "text-font": ["Archivo", "sans-serif"], "text-size": 11 }, paint: { "text-color": "#aab6bc", "text-halo-color": "#0c1114", "text-halo-width": 1.4 } },
  ],
};

/** Files are asked once. A level that is not there yet never clears the one on screen. */
const kept = new Map<string, Promise<GeoJSON.GeoJSON>>();
const file = (path: string) => {
  if (!kept.has(path)) kept.set(path, fetch(`/map/${path}.json`).then((r) => { if (!r.ok) throw new Error(path); return r.json(); }).catch((e) => { kept.delete(path); throw e; }));
  return kept.get(path)!;
};

export type Pin = { place: Place; grade: Grade; /** The level, as it is written. */ level: string };
type Props = { pins: Pin[]; aids: Aid[]; now: number; /** Shows what the satellites saw in May 2024 even where there is a drawn level. */ seen: boolean; chosen: string | null; cm: number | null; /** What the water on the map is: now, forecast, tried or of an old flood. */ told: string; lit: string | null; onChoose: (slug: string | null) => void; onLit: (slug: string | null) => void };

export function ValleyMap({ pins, aids, now, seen, chosen, cm, told, lit, onChoose, onLit }: Props) {
  const box = useRef<HTMLDivElement>(null), map = useRef<Chart | null>(null), [ready, setReady] = useState(false), [failed, setFailed] = useState(false);
  const [holders, setHolders] = useState<Record<string, HTMLElement>>({}), choose = useRef(onChoose);
  useEffect(() => { choose.current = onChoose; });
  const spots = useRef([...pins.map(({ place }) => ({ slug: place.slug, lon: place.lon, lat: place.lat })), ...aids.map(({ feed }) => ({ slug: feed.code, lon: feed.lon, lat: feed.lat }))]);

  useEffect(() => {
    let made: Chart;
    try {
      made = new Chart({ container: box.current!, style: STYLE, bounds: HOME, fitBoundsOptions: { padding: 24 }, maxBounds: EDGE, maxZoom: 16.5, dragRotate: false, touchPitch: false, pitchWithRotate: false, attributionControl: false, fadeDuration: 0 });
    } catch { queueMicrotask(() => setFailed(true)); return; }
    made.touchZoomRotate.disableRotation(); made.keyboard.disableRotation();
    made.on("load", () => setReady(true));
    // A click on the land, not a drag: the choice is cleared. Pins keep their own clicks.
    made.on("click", () => choose.current(null));
    const all: Record<string, HTMLElement> = {};
    for (const { slug, lon, lat } of spots.current) { all[slug] = document.createElement("div"); new Marker({ element: all[slug], anchor: "center" }).setLngLat([lon, lat]).addTo(made); }
    map.current = made; queueMicrotask(() => setHolders(all));
    return () => { map.current = null; setReady(false); made.remove(); };
  }, []);

  const place = pins.find((p) => p.place.slug === chosen)?.place ?? null;
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches, duration = still ? 0 : 1100;
    if (!place) { m.fitBounds(HOME, { padding: 24, duration }); return; }
    m.flyTo({ center: [place.lon, place.lat], zoom: place.slug === "nova-palmira" ? 12.5 : 13.1, duration, essential: false });
    let live = true;
    const put = (source: string, path: string) => file(path).then((data) => { if (live) (m.getSource(source) as GeoJSONSource).setData(data); }, () => { if (live) (m.getSource(source) as GeoJSONSource).setData(NOTHING); });
    put("streets", `${place.slug}/streets`);
    return () => { live = false; };
  }, [place, ready]);

  const sight = place && place.slug !== "nova-palmira" && (seen || !outlines(place).length) ? `${place.slug}/2024` : null;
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

  return (
    <div className="map">
      <div ref={box} className="ground" />
      {failed && <p className="nomap">Este navegador não conseguiu abrir o mapa. A lista ao lado e os números continuam valendo.</p>}
      {pins.map(({ place: p, grade, level: said }) => holders[p.slug] && createPortal(
        <button
          type="button" className={`pin ${grade} ${LEFT.has(p.slug) ? "left" : ""} ${chosen === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`}
          aria-label={`${p.name}: ${NAMES[grade]}, ${said}`} aria-pressed={chosen === p.slug}
          onClick={(e) => { e.stopPropagation(); onChoose(p.slug); }} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)} onFocus={() => onLit(p.slug)} onBlur={() => onLit(null)}
        >
          <i /><span><b>{p.name}</b><em>{said}</em></span>
        </button>, holders[p.slug], p.slug))}
      {aids.map(({ feed, helps }) => {
        const { last, speed } = feed, fresh = last && now - last[0] < 6 * 3_600_000, names = helps.map((p) => p.name).join(" e ");
        return holders[feed.code] && createPortal(
          <button type="button" className={`aid ${LEFT.has(feed.code) ? "left" : ""} ${fresh ? "" : "blind"} ${helps.some((p) => p.slug === (lit ?? chosen)) ? "helps" : ""}`} aria-label={`Régua ${feed.name}, ${feed.river}: ${last ? metres(last[1]) : "sem leitura"}. Ajuda a prever ${names}.`} onClick={(e) => { e.stopPropagation(); onChoose(helps[0].slug); }}>
            <i /><span>{fresh ? metres(last[1]) : "sem leitura"}{fresh && speed !== null && Math.abs(speed) >= 1.5 ? <em> {rate(speed)}</em> : null}</span>
            <span className="more"><b>{feed.name}</b><em>{feed.river}</em><em>{last ? `${metres(last[1])}${fresh && speed !== null ? `, ${speedOf(speed)}` : `, ${ago(now - last[0])}`}` : "sem leitura"}</em><em>Ajuda a prever {names}</em></span>
          </button>, holders[feed.code], feed.code);
      })}
      <div className="zoom">
        <button type="button" aria-label="Aproximar" onClick={() => map.current?.zoomIn()}>+</button>
        <button type="button" aria-label="Afastar" onClick={() => map.current?.zoomOut()}>−</button>
        <button type="button" aria-label="Ver os dois vales" onClick={() => { onChoose(null); map.current?.fitBounds(HOME, { padding: 24 }); }}>⤢</button>
      </div>
      <div className="keys">
        {level && <p><i className="water" />{told}. No pontilhado o estudo oficial acaba, a água não.</p>}
        {sight && <p><i className="sight" />Onde os satélites viram água em maio de 2024</p>}
        {!place && <p><i className="aid-key" />Régua de apoio rio acima: ajuda a prever, sem aviso próprio</p>}
        <p className="credit">Ruas e rios: OpenStreetMap. Alagamento: SGB e IPH-UFRGS.</p>
      </div>
    </div>
  );
}
