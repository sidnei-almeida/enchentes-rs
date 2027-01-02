"use client";

import { Map as Chart, Marker, setWorkerUrl, type GeoJSONSource } from "maplibre-gl";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { addIcons, calledIn, kindsOf } from "@/lib/icons";
import { unpacked } from "@/lib/packed";
import { ALONG, built, calling, DEPTHS, CALLED, dryOver, first, HEATED, heated, NAMED, NOTHING, of, OVER, reachedOnly, service, STILL, STYLE } from "@/lib/mapStyle";
import { Photo, YEAR } from "@/lib/photo";
import { drawnOf, GRADES, isRelief, isSpeaking, isWalled, namesOf, rareOf, waterAt, type Grade } from "@/lib/risk";
import type { Gauge, Place } from "@/lib/types";
import { isLight } from "@/lib/light";
import { UNDER, Water as Moving, type Pool } from "@/lib/water";
import { Icon } from "./Icon";
import { Sign, Told } from "./Mark";
import { useSay } from "./Say";

// The engine draws in a worker of its own, which has to be a file of this site.
setWorkerUrl(new URL("maplibre-gl/dist/maplibre-gl-worker.mjs", import.meta.url).toString());

type Box = [number, number, number, number];
/** The state, and how far from it the reader can go. */
const HOME: Box = [-57.75, -33.8, -49.6, -27.02], EDGE: Box = [-70, -40, -37.5, -20.5];
const HOT: Grade[] = ["flood", "alarm", "attention"];

/** Files are asked once. A level that is not there yet never clears the one on screen. */
const kept = new Map<string, Promise<GeoJSON.FeatureCollection>>();
const file = (path: string) => {
  if (!kept.has(path)) kept.set(path, fetch(path.startsWith("/") ? path : `/map/${path}.json`).then((r) => { if (!r.ok) throw new Error(path); return r.json(); }).then(unpacked).catch((e) => { kept.delete(path); throw e; }));
  return kept.get(path)!;
};

export type Pin = { place: Place; grade: Grade; /** The level, as it is written. */ level: string };
export type Water = { /** The level of the river that the water on the map belongs to. */ cm: number | null; /** What it is: now, forecast, tried or of an old flood. */ told: string; /** How far an old flood went: a file, and what it is. */ ran: string | null; ranTold: string; /** The level the forecast may get to, for the buildings. */ next: number | null; /** The water of now in the other places that are flooded. */ others: Pool[] };
/** The whole state in one measure: how much of it each municipality has, from 0 to 1. */
export type Heat = { of: [string, number][]; title: string; low: string; high: string };
type Props = { pins: Pin[]; gauges: Gauge[]; now: number; water: Water; heat: Heat | null; chosen: string | null; lit: string | null; /** Places that do not answer in this view are not on the map. */ only: Set<string> | null; /** Whether they are few because of a filter: with no town chosen the map goes to them. */ near: boolean; /** Warnings stand out on the map only in the view of now. */ warnings: boolean; onChoose: (slug: string | null) => void; onWhole: () => void; /** The first picture is there. */ onDrawn: (drawn: boolean) => void; onLit: (slug: string | null) => void };
type Spot = { x: number; y: number } | null;
/** Where the chosen place is when it is not in front of the reader: out of sight, with the way to it, or too small. */
type Away = { x: number; y: number; turn: number; out: boolean } | null;
type Item = { slug: string; lon: number; lat: number; width: number; height: number; hot: boolean };

/** The panels that lie on the map, in its own pixels: nothing is written under them. */
function covers(map: Chart): Box[] {
  const own = map.getContainer().getBoundingClientRect();
  return [...document.querySelectorAll("[data-cover]")].map((e) => e.getBoundingClientRect()).filter((r) => r.width > 0 && r.top < own.bottom - 4 && r.bottom > own.top + 4 && r.left < own.right - 4).map((r) => [r.left - own.left - 6, r.top - own.top - 6, r.right - own.left + 6, r.bottom - own.top + 6]);
}
/** The part of the map that no panel covers is where things are centred. */
function room(map: Chart) {
  const { clientWidth: w, clientHeight: h } = map.getContainer(), all = covers(map), side = all.find((b) => b[2] > w - 40 && b[3] - b[1] > h * 0.6), strip = all.find((b) => b[3] > h - 40 && b[2] - b[0] > w * 0.4);
  // On a phone the title takes the top of the map.
  return { top: w < 700 ? Math.max(0, ...all.filter((b) => b[1] < 20 && b[3] < h * 0.4).map((b) => b[3] - 8)) : 0, left: 0, right: side ? Math.max(0, w - side[0]) : 0, bottom: strip ? Math.max(0, h - strip[1]) : 0 };
}

/** A spot for each name, so that none covers another one, a mark or a panel. The worst places choose first, and a warned one may cover the
 * mark of a calm one; who finds no room is a mark alone. */
function arrange(map: Chart, order: Item[], unit: number): Record<string, Spot> {
  const at = order.map((p) => map.project([p.lon, p.lat])), taken: Box[] = covers(map), out: Record<string, Spot> = {}, { clientWidth: w, clientHeight: h } = map.getContainer();
  const apart = (a: Box, b: Box) => a[2] < b[0] || a[0] > b[2] || a[3] < b[1] || a[1] > b[3];
  const marks = at.map(({ x, y }, i): Box => { const r = (order[i].hot ? 13 : 8) * unit; return [x - r, y - r, x + r, y + r]; });
  order.forEach((p, i) => {
    const { x, y } = at[i], { width: a, height: b } = p;
    if (x < -20 || y < -20 || x > w + 20 || y > h + 20 || !a) { out[p.slug] = null; return; }
    const o = (p.hot ? 17 : 11) * unit;
    const tries = [{ x: o, y: -b / 2 }, { x: -o - a, y: -b / 2 }, { x: -a / 2, y: -o - b }, { x: -a / 2, y: o }], box = (t: { x: number; y: number }): Box => [x + t.x, y + t.y, x + t.x + a, y + t.y + b];
    const free = tries.find((t) => { const one = box(t); return one[0] > 4 && one[1] > 4 && one[2] < w - 4 && one[3] < h - 4 && taken.every((o) => apart(one, o)) && marks.every((m, j) => j === i || (p.hot && !order[j].hot) || apart(one, m)); });
    out[p.slug] = free ? { x: Math.round(free.x), y: Math.round(free.y) } : null;
    if (free) taken.push(box(free));
  });
  return out;
}

/** An arrow on the edge of the map, in the direction of a point that is out of sight, clear of the panels. */
function edgeTo(map: Chart, at: { x: number; y: number }, unit: number): Away {
  const { clientWidth, clientHeight } = map.getContainer(), side = room(map), w = clientWidth - side.right, h = clientHeight - side.bottom, x0 = w / 2, y0 = (side.top + h) / 2;
  if (at.x > 0 && at.y > side.top && at.x < w && at.y < h) return null;
  const dx = at.x - x0, dy = at.y - y0, far = { x: x0 - 74 * unit, y: (h - side.top) / 2 - 26 * unit }, k = Math.min(far.x / Math.max(1, Math.abs(dx)), far.y / Math.max(1, Math.abs(dy)));
  const spot = { x: x0 + dx * k, y: y0 + dy * k }, half = [72 * unit, 20 * unit];
  for (const c of covers(map)) if (c[2] < w + 20 && spot.x + half[0] > c[0] && spot.x - half[0] < c[2] && spot.y + half[1] > c[1] && spot.y - half[1] < c[3]) { if (c[1] < h / 2) spot.y = c[3] + half[1]; else spot.y = c[1] - half[1]; }
  return { x: Math.round(spot.x), y: Math.round(spot.y), turn: Math.atan2(at.y - spot.y, at.x - spot.x), out: true };
}

const rings = (f: GeoJSON.Feature) => (f.geometry.type === "Polygon" ? [f.geometry.coordinates] : f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : []);
/** Everything but one municipality. */
const around = (all: GeoJSON.Feature[]): GeoJSON.FeatureCollection => (all.length ? { type: "FeatureCollection", features: [...all.slice(1), { type: "Feature", properties: {}, geometry: { type: "Polygon", coordinates: [[[-80, -45], [-30, -45], [-30, -12], [-80, -12], [-80, -45]], ...rings(all[0]).map((p) => p[0])] } }] } : NOTHING);
/** How close a town is seen: near enough to tell the blocks, and as much of its municipality as fits. */
function closeTo(m: Chart, place: Place, limit: GeoJSON.Feature | undefined) {
  const near = place.slug === "passo-mariano-pinto" ? 12.2 : place.slug === "nova-palmira" ? 12.8 : isRelief(place) ? 13 : 13.3, all = limit ? rings(limit).flatMap((p) => p[0]) : [];
  if (!all.length) return near;
  const x = all.map((c) => c[0]), y = all.map((c) => c[1]), fit = m.cameraForBounds([Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)], { padding: 30 })?.zoom ?? near;
  return Math.min(near, Math.max(near - 0.7, fit));
}

/** Takes the map to a place, or back to the whole state, and remembers how close it was seen. */
function goTo(m: Chart, place: Place | null, gauges: Gauge[], picked: React.RefObject<{ lon: number; lat: number; zoom: number } | null>, limits: GeoJSON.Feature[], some: Place[] | null) {
  const duration = matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 1500;
  m.setPadding(room(m)); picked.current = null;
  if (!place && some?.length) { const x = some.map((s) => s.lon), y = some.map((s) => s.lat); m.fitBounds([Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)], { padding: { top: 130, bottom: 90, left: 110, right: 130 }, maxZoom: 8.6, duration }); return; }
  if (!place) { m.fitBounds(HOME, { padding: 18, duration }); return; }
  if (drawnOf(place)) { const zoom = closeTo(m, place, limits.find((f) => f.properties?.s === place.slug)); const from = m.getCenter(), far = Math.hypot(from.lng - place.lon, from.lat - place.lat), hop = m.getZoom() > 10.5 && far > 0.05;
    // Between two towns it goes up until both are in sight, and comes down on the other one.
    m.flyTo({ center: [place.lon, place.lat], zoom, duration: duration && (hop ? 1900 + Math.min(1500, far * 420) : duration), curve: hop ? 1.55 : 1.42, essential: false }); picked.current = { lon: place.lon, lat: place.lat, zoom }; return; }
  // The place and the gauges its forecast hears, so that the water that comes is in sight.
  const all = [place, ...gauges.filter((g) => place.feeds.includes(g.code))], x = all.map((s) => s.lon), y = all.map((s) => s.lat), goal = { lon: place.lon, lat: place.lat, zoom: 7.6 };
  m.fitBounds([Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)], { padding: { top: 90, bottom: 70, left: 130, right: 130 }, maxZoom: 9.3, duration });
  picked.current = goal; m.once("moveend", () => { if (picked.current === goal) goal.zoom = m.getZoom(); });
}

export function StateMap({ pins: every, gauges, now, water, heat, chosen, lit, only, near, warnings, onChoose, onWhole, onLit, onDrawn }: Props) {
  const s = useSay(), { t, metres, signed } = s, names = namesOf(s), kinds = kindsOf(s), stand = warnings || heat !== null;
  const box = useRef<HTMLDivElement>(null), map = useRef<Chart | null>(null), moving = useRef<Moving | null>(null), limits = useRef<GeoJSON.Feature[]>([]), [ready, setReady] = useState(false), [failed, setFailed] = useState(false), [far, setFar] = useState(true);
  const [spots, setSpots] = useState<Record<string, Spot>>({}), [holders, setHolders] = useState<Record<string, HTMLElement>>({});
  const [over, setOver] = useState<{ kind: "gauge" | "place" | "service"; key: string; text?: string; level?: number; x: number; y: number; left: boolean; up: boolean } | null>(null);
  const [rivers, setRivers] = useState(false), [flows, setFlows] = useState(false), [photo, setPhoto] = useState(false), land = useRef<Photo | null>(null);
  const [away, setAway] = useState<Away>(null), picked = useRef<{ lon: number; lat: number; zoom: number } | null>(null);
  const choose = useRef(onChoose), point_ = useRef(onLit), may = useRef(only), own_ = useRef(chosen), drawn_ = useRef(onDrawn), order = useRef<string[]>([]), hot = useRef(new Set<string>());
  useEffect(() => { choose.current = onChoose; point_.current = onLit; may.current = only; own_.current = chosen; drawn_.current = onDrawn; });
  const pins = useMemo(() => (only ? every.filter((p) => only.has(p.place.slug)) : every), [every, only]), some = near ? pins.map((p) => p.place) : null, group = near ? pins.map((p) => p.place.slug).join() : "";
  const marks = useRef(every.map(({ place }) => ({ slug: place.slug, lon: place.lon, lat: place.lat })));

  useEffect(() => {
    let made: Chart, timer = 0; const light = isLight();
    try {
      made = new Chart({ container: box.current!, style: STYLE, bounds: HOME, fitBoundsOptions: { padding: 18 }, maxBounds: EDGE, maxZoom: 16.5, dragRotate: false, touchPitch: false, pitchWithRotate: false, attributionControl: false, fadeDuration: 0, pixelRatio: Math.min(devicePixelRatio, light ? 1.5 : 2) });
    } catch { queueMicrotask(() => { setFailed(true); drawn_.current(true); }); return; }
    made.touchZoomRotate.disableRotation(); made.keyboard.disableRotation();
    made.on("style.load", () => addIcons(made));
    file("limits").then((all) => { limits.current = all.features; }, () => {});
    made.on("load", () => { made.setPadding(room(made)); made.fitBounds(HOME, { padding: 18, duration: 0 }); setReady(true); drawn_.current(true); });
    // A municipality answers all over, not only on its sign. Of two places in one municipality the nearest answers.
    const under = (at: { x: number; y: number }) => {
      const some = made.getLayer("places") ? made.queryRenderedFeatures([at.x, at.y], { layers: ["places"] }).map((f) => f.properties.s as string).filter((s) => !may.current || may.current.has(s)) : [];
      const far = (slug: string) => { const m = marks.current.find((one) => one.slug === slug)!, p = made.project([m.lon, m.lat]); return Math.hypot(p.x - at.x, p.y - at.y); };
      return some.sort((a, b) => far(a) - far(b))[0] ?? null;
    };
    // A click on the land, not a drag: another municipality is chosen, or the choice is cleared. Signs keep their own clicks.
    made.on("click", (e) => { const slug = under(e.point); if (!slug || slug !== own_.current) choose.current(slug); });
    let on: string | null = null;
    const pass = (slug: string | null) => { if (slug === on) return; on = slug; box.current?.classList.toggle("on", !!slug); point_.current(slug); };
    made.on("mousemove", (e) => { if ((e.originalEvent.target as Element).closest(".pin") || made.isMoving()) return; pass(made.getZoom() < 10.5 ? under(e.point) : null); }); made.on("mouseout", (e) => { if ((e.originalEvent.relatedTarget as Element | null)?.closest?.(".pin")) on = null; else pass(null); });
    const all: Record<string, HTMLElement> = {};
    for (const { slug, lon, lat } of marks.current) { all[slug] = document.createElement("div"); new Marker({ element: all[slug], anchor: "center" }).setLngLat([lon, lat]).addTo(made); }
    const place = () => {
      timer = 0;
      const unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
      const rows = [...marks.current].sort((a, b) => order.current.indexOf(a.slug) - order.current.indexOf(b.slug)).map((s) => { const text = all[s.slug].querySelector<HTMLElement>(".said"); return { ...s, hot: hot.current.has(s.slug), width: text?.offsetWidth ?? 0, height: text?.offsetHeight ?? 0 }; });
      const next = arrange(made, rows, unit);
      setFar(made.getZoom() < 7.8);
      const goal = picked.current, edge = goal ? edgeTo(made, made.project([goal.lon, goal.lat]), unit) : null, lost = made.isMoving() && !hand ? null : edge ?? (goal && made.getZoom() < goal.zoom - 1.7 ? { x: 0, y: 0, turn: 0, out: false } : null);
      setAway((old) => (old?.x === lost?.x && old?.y === lost?.y && old?.out === lost?.out ? old : lost));
      setSpots((old) => (rows.every((r) => r.slug in old && old[r.slug]?.x === next[r.slug]?.x && old[r.slug]?.y === next[r.slug]?.y) ? old : next));
    };
    // The names go with their marks by themselves. While the map moves they look for a better side only a few times in a second.
    const soon = () => { if (made.isMoving()) timer ||= window.setTimeout(place, 180); else { clearTimeout(timer); timer = window.setTimeout(place, 0); } };
    // The way back is offered to who dragged the map away, not while the map goes by itself from one town to another.
    let hand = false; made.on("movestart", (e) => { hand = !!e.originalEvent; }); made.on("moveend", soon);
    made.on("move", soon); made.on("resize", () => { made.setPadding(room(made)); soon(); }); box.current!.addEventListener("arrange", soon);
    const about = (kind: "gauge" | "service") => (e: { features?: GeoJSON.Feature[]; point: { x: number; y: number }; originalEvent: MouseEvent }) => { if ((e.originalEvent.target as Element).closest(".pin")) return; const p = e.features?.[0]?.properties, { clientWidth: w, clientHeight: h } = made.getContainer(); if (p) setOver({ kind, key: p.code ?? p.n, text: p.k, level: p.l, x: e.point.x, y: e.point.y, left: e.point.x > w * 0.55, up: e.point.y > h * 0.5 }); };
    made.on("mousemove", "gauges", about("gauge")); made.on("mousemove", "services", about("service"));
    // Going from a gauge to a place the pointer leaves the gauge last: that must not close what the place has just opened.
    const leave = () => setOver((old) => (old?.kind === "place" ? old : null));
    made.on("mouseleave", "gauges", leave); made.on("mouseleave", "services", leave); made.on("movestart", () => setOver(null));
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    // Where the moving water cannot run, the map draws a still one.
    const settle = () => { moving.current = null; queueMicrotask(() => setFlows(false)); };
    try { moving.current = new Moving(made, still, light, settle); queueMicrotask(() => setFlows(true)); } catch (e) { console.warn("Water without movement:", e); }
    // Around the state the page shows its points; on the way to a town they give place to the land.
    const dots = document.createElement("div"); dots.className = "dots"; made.getCanvasContainer().prepend(dots);
    const open = () => dots.style.setProperty("--far", String(Math.min(1, Math.max(0, UNDER - 0.1 - made.getZoom())))); made.on("zoom", open); open();
    land.current = new Photo(made, dots);
    map.current = made; queueMicrotask(() => setHolders(all));
    return () => { moving.current?.stop(); moving.current = null; land.current?.stop(); land.current = null; map.current = null; clearTimeout(timer); setReady(false); made.remove(); };
  }, []);

  // The names find their places again when a level, a warning or a panel changes.
  useEffect(() => {
    order.current = [...pins].sort((a, b) => Number(b.place.slug === chosen) - Number(a.place.slug === chosen) || GRADES.indexOf(a.grade) - GRADES.indexOf(b.grade)).map((p) => p.place.slug);
    hot.current = new Set(pins.filter((p) => stand && HOT.includes(p.grade)).map((p) => p.place.slug));
    box.current?.dispatchEvent(new Event("arrange"));
  }, [pins, chosen, holders, ready, stand, only]);

  const written = useRef(""), own = useMemo(() => new Set(every.map((p) => p.place.gauge)), [every]);
  useEffect(() => {
    if (!map.current || !ready) { written.current = ""; return; }
    const features = gauges.filter((g) => !own.has(g.code)).map((g) => { const on = isSpeaking(g, now), r = on ? rareOf(g) : -1, way = !on ? "mute" : g.speed === null || Math.abs(g.speed) < 1.5 ? `still${r}` : g.speed > 0 ? `up${r}` : `down${r}`; return { type: "Feature" as const, properties: { code: g.code, r, icon: way, said: on && g.marks ? signed(g.last![1] - g.marks[0]) : "" }, geometry: { type: "Point" as const, coordinates: [g.lon, g.lat] } }; });
    // The clock alone changes nothing on the map.
    const same = JSON.stringify(features); if (same === written.current) return; written.current = same;
    (map.current.getSource("gauges") as GeoJSONSource).setData({ type: "FeatureCollection", features });
  }, [gauges, own, now, ready, signed]);
  // What the map itself writes changes with the language, but for the names on the doors.
  useEffect(() => { if (!map.current || !ready) return; for (const [layer, text] of NAMED[s.lang]) map.current.setLayoutProperty(layer, "text-field", text); map.current.getCanvas().setAttribute("aria-label", s.t("Mapa", "Map")); }, [s, ready]);
  useEffect(() => {
    if (!ready || !flows) return;
    let live = true;
    file("state").then((all) => { if (live) moving.current?.set(all.features.filter((f) => f.properties?.t === "river"), gauges.filter((g) => isSpeaking(g, now) && g.speed !== null).map((g) => ({ lon: g.lon, lat: g.lat, river: g.river, speed: g.speed! }))); }, () => {});
    return () => { live = false; };
    // The rivers are read again with new readings, not at each tick of the clock.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gauges, ready, flows]);

  const place = useMemo(() => pins.find((p) => p.place.slug === chosen)?.place ?? null, [pins, chosen]), slug = place?.slug, there = useRef<string | undefined>(undefined);
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const put = (source: string, data: GeoJSON.FeatureCollection) => (m.getSource(source) as GeoJSONSource).setData(data);
    if (!slug || slug !== there.current) { goTo(m, place, gauges, picked, limits.current, some); if (picked.current && place && drawnOf(place)) land.current?.heading(picked.current); }
    there.current = slug;
    if (!place || !drawnOf(place)) { if (place) for (const one of ["streets", "built", "services"]) put(one, NOTHING); return; }
    let live = true;
    const from = drawnOf(place)!.from;
    for (const [source, path] of [["streets", `${place.slug}/streets`], ["built", `${from}/built`], ["services", `${from}/services`]]) file(path).then((data) => { if (live) put(source, data); }, () => { if (live) put(source, NOTHING); });
    return () => { live = false; };
    // The place itself changes with every new reading; the map only moves when another one is chosen, or another filter.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, ready, group]);

  const { cm, told, ran, ranTold, next, others } = water, wet = place && cm !== null ? waterAt(place, cm) : null, deep = place && cm !== null && wet ? waterAt(place, cm - 200) : null;
  // Under the first level of a flood the water stays at the very level of the river: the next outline would already be a flood.
  const still = ready && !flows, early = !!place && cm !== null && cm < (drawnOf(place)?.levels[0] ?? 0), rest = wet && !early ? Number(wet.split("/")[1]) : null;
  useFile(map, ready, "ran", flows && next !== null ? null : ran); useFile(map, still, "flood", wet); useFile(map, still, "deep", deep); useFile(map, still, "now", (others.length < 9 && others.map((o) => `${o.slug}/${o.rest}`).join(" ")) || null);
  useEffect(() => { if (map.current && ready) for (const layer of STILL) map.current.setLayoutProperty(layer, "visibility", flows ? "none" : "visible"); }, [flows, ready]);
  const drawn = place && drawnOf(place) ? place.slug : null;
  useEffect(() => { if (ready) moving.current?.show([...(drawn ? [{ slug: drawn, cm, rest, next: ran ? next : null }] : []), ...others]); }, [ready, flows, drawn, cm, rest, next, ran, others]);
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    if (photo) file("state").then((all) => (map.current?.getSource("outside") as GeoJSONSource | undefined)?.setData(around(all.features.filter((f) => f.properties?.t === "state"))), () => {});
    land.current?.show(photo); for (const [layer, what, plain, over] of OVER) m.setPaintProperty(layer, what as "fill-opacity", (photo ? over : plain) as never);
  }, [photo, ready]);
  // The rivers of the state are there when they are asked for, and always from close. What is written along them comes after them.
  useEffect(() => {
    const m = map.current; if (!m || !ready) return;
    moving.current?.rivers(rivers);
    const range = (on: boolean) => { if (map.current) for (const layer of ALONG) m.setLayerZoomRange(layer, on ? (layer === "gauge-levels" ? 8.6 : layer === "river-names" ? 7.4 : 0) : 9.6, 24); };
    for (const layer of ALONG) m.setPaintProperty(layer, layer === "gauges" ? "icon-opacity" : "text-opacity", ["step", ["zoom"], Number(rivers), 9.6, 1]);
    if (rivers) { range(true); return; }
    const later = setTimeout(() => range(false), 700); return () => clearTimeout(later);
  }, [rivers, ready, flows]);
  // Where the warnings are, or how strong each municipality is in what the whole state shows: a town is more than the point of its gauge.
  const tints = heat ? heat.of.map(([s, n]) => `${s} ${heated(n).replaceAll(" ", "")}`).join(" ") : warnings ? pins.flatMap((p) => { const c = calling(p.grade); return c ? [`${p.place.slug} ${c.replaceAll(" ", "")}`] : []; }).join(" ") : "", warm = heat !== null, painted = useRef(new Map<string, string>());
  useEffect(() => {
    const m = map.current; if (!m || !ready) { painted.current.clear(); return; }
    const next = new Map<string, string>(), words = tints ? tints.split(" ") : [], old = painted.current; for (let i = 0; i < words.length; i += 2) next.set(words[i], words[i + 1]);
    for (const slug of old.keys()) if (!next.has(slug)) m.removeFeatureState({ source: "limits", id: slug });
    for (const [slug, c] of next) if (old.get(slug) !== c) m.setFeatureState({ source: "limits", id: slug }, { c });
    painted.current = next;
  }, [tints, ready]);
  useEffect(() => { if (map.current && ready) map.current.setPaintProperty("called", "fill-opacity", warm ? HEATED : CALLED); }, [warm, ready]);
  // From time to time a ring opens around each warned place, as from a stone in the water. Between one and the next the screen rests.
  const root = useRef<HTMLDivElement>(null), alarmed = warnings && far && pins.some((p) => HOT.includes(p.grade));
  useEffect(() => {
    const at = root.current; if (!at || !alarmed) return;
    let end = 0; const beat = () => { at.dataset.beat = ""; end = window.setTimeout(() => { delete at.dataset.beat; }, 2900); };
    const start = setTimeout(beat, 900), all = setInterval(beat, 8000);
    return () => { clearTimeout(start); clearInterval(all); clearTimeout(end); delete at.dataset.beat; };
  }, [alarmed]);
  useEffect(() => {
    if (!map.current || !ready) return;
    let live = true; map.current.setFilter("own-edge", of(slug ?? null));
    const put = (all: GeoJSON.Feature[]) => { if (live) (map.current?.getSource("veil") as GeoJSONSource | undefined)?.setData(around(all)); };
    if (slug) file(`${slug}/lit`).then((all) => put(all.features), () => put([])); else put([]);
    return () => { live = false; };
  }, [slug, ready]);
  useEffect(() => { if (map.current && ready) map.current.setFilter("lit-edge", of(lit === slug ? null : lit)); }, [lit, slug, ready]);
  // The water takes its time to get to each house: they light up with it, not with the number.
  const reached = place && drawnOf(place) ? cm : null, asked = useRef<string | undefined>(undefined), painting = useRef({ timer: 0, at: 0, paint: () => {} });
  useEffect(() => {
    if (!map.current || !ready) return;
    const one = map.current, paint = () => { if (map.current !== one || asked.current !== (drawn ?? undefined)) return; one.setPaintProperty("built", "fill-color", built(reached, next)); one.setLayoutProperty("services", "icon-image", service(reached)); one.setLayoutProperty("services", "symbol-sort-key", first(reached)); one.setPaintProperty("services", "icon-opacity", reachedOnly(reached)); };
    const same = asked.current === (drawn ?? undefined); asked.current = drawn ?? undefined;
    // Every change makes the map go over all the houses: with the river on its way up that is done once in a while, always with the last level.
    const { current: due } = painting; due.paint = paint;
    if (!same || !flows) { clearTimeout(due.timer); due.timer = 0; paint(); return; }
    due.timer ||= window.setTimeout(() => { due.timer = 0; due.at = performance.now(); due.paint(); }, Math.max(700, 1500 - (performance.now() - due.at)));
  }, [reached, next, ready, drawn, flows]);

  useEffect(() => { if (map.current && ready) map.current.setPaintProperty("built", "fill-opacity", dryOver(reached, next, photo)); }, [reached, next, photo, ready]);

  const gauge = over?.kind === "gauge" ? gauges.find((g) => g.code === over.key) : undefined, pointed = over?.kind === "place" ? pins.find((p) => p.place.slug === over.key) : undefined;
  const point = (p: Place) => { const m = map.current; if (!m) return; const at = m.project([p.lon, p.lat]), { clientWidth: w, clientHeight: h } = m.getContainer(); setOver({ kind: "place", key: p.slug, x: at.x, y: at.y, left: at.x > w * 0.5, up: at.y > h * 0.5 }); };
  const guess = place && wet && drawnOf(place)!.guess;
  return (
    <div ref={root} className={`map ${far ? "far-off" : ""} ${away ? "away" : ""} ${place && !warnings ? "alone" : ""} ${photo ? "pictured" : ""}`}>
      <div ref={box} className="ground" />
      <div className="frame" aria-hidden><i /><i /><i /><i /></div>
      {failed && <p className="nomap">{t("Este navegador não conseguiu abrir o mapa. A lista ao lado e os números continuam valendo.", "This browser could not open the map. The list beside it and the numbers still hold.")}</p>}
      {pins.map(({ place: p, grade, level: said }) => { const spot = spots[p.slug]; return holders[p.slug] && createPortal(
        <button
          type="button" className={`pin ${grade} ${p.old && warnings ? "old" : ""} ${heat ? "told" : ""} ${stand && HOT.includes(grade) ? "hot" : ""} ${chosen === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`}
          aria-label={`${p.name}: ${names[grade]}, ${said}`} aria-pressed={chosen === p.slug}
          onClick={(e) => { e.stopPropagation(); setOver(null); if (chosen === p.slug && map.current) goTo(map.current, p, gauges, picked, limits.current, null); else onChoose(p.slug); }} onPointerEnter={(e) => { onLit(p.slug); if (e.pointerType === "mouse" && warnings) point(p); }} onPointerLeave={() => { onLit(null); setOver(null); }} onFocus={() => onLit(p.slug)} onBlur={() => onLit(null)}
        >
          {alarmed && !p.old && HOT.includes(grade) && <><i className="ring" />{grade === "flood" && <i className="ring" />}</>}
          <Sign grade={heat ? "none" : grade} />
          <span className={`tag ${spot ? "" : "away"}`} style={spot ? { transform: `translate(${spot.x}px, ${spot.y}px)` } : undefined}>
            <span className="said"><b>{p.name}</b>{(chosen === p.slug || grade === "blind" || (stand && HOT.includes(grade))) && said && <em>{said}</em>}</span>
          </span>
        </button>, holders[p.slug], p.slug); })}
      {over && (gauge || pointed || over.kind === "service") && (
        <div className={`about ${over.kind} ${over.left ? "left" : ""} ${over.up ? "up" : ""}`} style={{ left: over.x, top: over.y }}>
          {pointed && <Told place={pointed.place} grade={pointed.grade} now={now} />}
          {gauge && <GaugeTold gauge={gauge} now={now} helps={every.filter((p) => p.place.feeds.includes(gauge.code)).map((p) => p.place.name)} />}
          {over.kind === "service" && <><header><b>{calledIn(s, over.key)}</b></header>{over.text && kinds[over.text] !== calledIn(s, over.key) && <p>{kinds[over.text]}</p>}<p>{!over.level ? t("A água não chega aqui em nenhum nível desenhado.", "The water does not get here at any level drawn.") : `${t("A água chega com o rio em", "The water gets here with the river at")} ${metres(over.level)}${reached !== null && over.level <= reached ? t(": já alcançada neste nível.", ": already reached at this level.") : "."}`}</p></>}
        </div>
      )}
      {place && away?.out && <button type="button" className="edge" style={{ left: away.x, top: away.y }} aria-label={t(`${place.name} está fora da tela: ir até lá`, `${place.name} is off the screen: go there`)} onClick={() => map.current && goTo(map.current, place, gauges, picked, limits.current, null)}><i style={{ rotate: `${away.turn}rad` }}>➔</i>{place.name}</button>}
      {place && away && <button type="button" className="return" onClick={() => map.current && goTo(map.current, place, gauges, picked, limits.current, null)}>{t("Voltar para", "Back to")} {place.name}</button>}
      <div className="zoom" data-cover>
        <button type="button" className="switch" aria-pressed={photo} onClick={() => setPhoto(!photo)}>{t("Satélite", "Satellite")}</button>
        <button type="button" className="switch" aria-pressed={rivers} onClick={() => setRivers(!rivers)}>{t("Rios", "Rivers")}</button>
        <button type="button" aria-label={t("Aproximar", "Zoom in")} onClick={() => map.current?.zoomIn()}><Icon name="more" /></button>
        <button type="button" aria-label={t("Afastar", "Zoom out")} onClick={() => map.current?.zoomOut()}><Icon name="less" /></button>
        <button type="button" aria-label={t("Ver o estado todo", "See the whole state")} onClick={() => { onWhole(); if (map.current) goTo(map.current, null, gauges, picked, limits.current, null); }}><Icon name="whole" /></button>
      </div>
      <div className="keys" data-cover>
        {heat && heat.of.length > 0 && <p>{heat.title}: {heat.low}<i className="depths heat" />{heat.high}</p>}
        {wet && <p><i className="water" />{told}{guess ? t(", estimada pelo relevo", ", estimated from the terrain") : ""}</p>}
        {wet && early && place && <p>{t(`Antes da inundação o erro é maior. As casas só contam a partir de ${metres(place.flood)}.`, `Below the flood level the error is larger. Homes only count from ${metres(place.flood)} up.`)}</p>}
        {next !== null && ran && <p><i className="coming" />{ranTold}</p>}
        {next === null && ran && <p><i className="sight" />{ranTold}</p>}
        {wet && !early && <p>{t("Água na construção: rasa", "Water at the building: shallow")}<i className="depths" style={{ background: `linear-gradient(90deg, ${DEPTHS.map(([cm, c]) => `${c} ${cm / 6}%`).join(", ")})` }} />{t("6 m ou mais", "6 m or more")}{next !== null && ran && <><i className="hit may" />{t("que a previsão alcança", "within the forecast")}</>}</p>}
        {place && isWalled(place) && (wet || ran) && <p>{t("Os diques não entram na conta: atrás deles, é a água que viria se falhassem.", "The levees are not counted: behind them is the water that would come if they failed.")}</p>}
        {!place && rivers && gauges.length > 0 && <p><s><Icon name="rising" /></s>{t("Régua subindo", "Gauge rising")}<s><Icon name="falling" /></s>{t("baixando", "falling")}<s className="rare"><Icon name="rising" /></s>{t("muito acima do comum", "far above the usual level")}</p>}
        {photo && <p>{t(`Foto de satélite de ${YEAR}, com o rio normal: não é de agora.`, `Satellite photo from ${YEAR}, with the river at its usual level: this is not now.`)}</p>}
        {photo && <p className="credit">{t("Foto", "Photo")}: <a href="https://cloudless.eox.at" target="_blank" rel="noreferrer">EOxCloudless</a>, EOX IT Services GmbH (Copernicus Sentinel {YEAR}), CC BY-NC-SA 4.0</p>}
        {(place || rivers) && <p className="credit">OpenStreetMap, SGB, IPH-UFRGS, ANADEM, IBGE, Copernicus, Microsoft {t("e", "and")} Google</p>}
      </div>
    </div>
  );
}

/** Keeps a source of the map on a file, or on several together, with a space between them. */
function useFile(map: React.RefObject<Chart | null>, ready: boolean, source: string, path: string | null) {
  useEffect(() => {
    if (!map.current || !ready) return;
    const one = map.current.getSource(source) as GeoJSONSource;
    if (!path) { one.setData(NOTHING); return; }
    let live = true;
    Promise.all(path.split(" ").map(file)).then((all) => { if (live) one.setData(all.length === 1 ? all[0] : { type: "FeatureCollection", features: all.flatMap((f) => f.features) }); }, () => {});
    return () => { live = false; };
  }, [map, ready, source, path]);
}

/** A gauge with no official flood level is told against its own past: where it stands among all its readings. */
function GaugeTold({ gauge, now, helps }: { gauge: Gauge; now: number; helps: string[] }) {
  const s = useSay(), { t, ago, metres, speedOf } = s, on = isSpeaking(gauge, now), marks = gauge.marks, last = gauge.last, top = marks && last ? Math.max(marks[3], last[1]) : 1, low = marks && last ? Math.min(marks[0], last[1]) - (top - marks[0]) * 0.12 : 0, at = (cm: number) => `${((cm - low) / (top - low)) * 100}%`;
  return (
    <>
      <header><div><b>{gauge.name}</b><span>{s.riverOf(gauge.river)}, {gauge.town}</span></div></header>
      <p className="big">{last ? metres(last[1]) : t("sem leitura", "no reading")}{last && <small>{on && gauge.speed !== null ? speedOf(gauge.speed) : ago(now - last[0])}</small>}</p>
      {marks && last && <><div className="scale"><i style={{ width: at(last[1]) }} />{[marks[0], marks[1], marks[2]].map((m, i) => <u key={i} style={{ left: at(m) }} />)}</div><p>{on ? [t("Dentro do comum para esta régua.", "Within the usual range of this gauge."), t(`Mais alto que em 90% das leituras desde ${gauge.since}.`, `Higher than 90% of its readings since ${gauge.since}.`), t(`Mais alto que em 99% das leituras desde ${gauge.since}.`, `Higher than 99% of its readings since ${gauge.since}.`)][rareOf(gauge)] : t("Sem leitura recente.", "No recent reading.")} {t("Comum", "Usual")} {metres(marks[0])}, {t("recorde", "record")} {metres(marks[3])}.</p></>}
      {helps.length > 0 && <p>{t("Ajuda a prever", "Helps to forecast")} {helps.slice(0, 4).join(", ")}{helps.length > 4 ? t(` e mais ${helps.length - 4}`, ` and ${helps.length - 4} more`) : ""}.</p>}
    </>
  );
}
