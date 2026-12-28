"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ALL, BASINS, basinsOf, fits, gaugesOf, type Filter } from "@/lib/filter";
import { lastSeen, momentsOf, paceAt, topOf } from "@/lib/film";
import { byLast, contactOf, drawnOf, gradeIn, gradeOf, GRADES, held, holds, hoursOf, isFresh, isSparse, isStudied, lateOnes, levelAt, levelOf, mostOf, muteOnes, OVERDUE, PUDDLE, sensesOf, share, speaks, summary, waterAt, type Grade } from "@/lib/risk";
import type { Say } from "@/lib/say";
import type { Film, Flood, Pass, Place, State } from "@/lib/types";
import type { Pool } from "@/lib/water";
import { Flow, Small } from "./Flow";
import { Homes } from "./Homes";
import { Icon } from "./Icon";
import { Opening } from "./Emblem";
import { Overview } from "./Overview";
import { monthAt, monthName, Months, oldOf, OldFloods, overBy, type Old } from "./OldFloods";
import { filmOf, isGreat, PastChart, PastSide, Record as Ages } from "./PastFlood";
import { Rail, type View } from "./Rail";
import { ClimbAll, hitsAt, RiseAll, RiseAllChart } from "./RiseAll";
import { useSay } from "./Say";
import { Scores } from "./Scores";
import { Climb, Now, Rise } from "./Side";
import type { Heat, Water } from "./StateMap";
import { useFresh } from "./useFresh";

const StateMap = dynamic(() => import("./StateMap").then((m) => m.StateMap), { ssr: false, loading: () => <div className="map" /> });
/** Their levels are of now: the other views show other hours. */
const EYES = ["mucum", "encantado", "estrela", "lajeado", "sao-sebastiao-do-cai", "montenegro"]; // the flood of 2024 as the satellites saw it
/** What the radar saw, what it cannot see, and when it comes back. */
const passed = ({ t, metres, decimal, dateIn }: Say, place: Place, p: Pass, now: number) => {
  const end = p.next !== null && p.next > now ? t(`O satélite volta perto de ${dateIn(p.next)}.`, `The satellite comes back around ${dateIn(p.next)}.`) : "";
  if (p.wind || p.km2 === null) return `${t("Ventava quando o satélite passou: as ondas escondem a água do radar, e esta imagem não serve.", "It was windy when the satellite passed: waves hide the water from the radar, and this image is of no use.")} ${end}`;
  const river = p.cm === null ? t("O radar", "The radar") : t(`Com o rio em ${metres(p.cm)}, o radar`, `With the river at ${metres(p.cm)}, the radar`);
  const saw = p.km2 < PUDDLE ? t("não viu água do rio fora do leito.", "saw no river water outside the riverbed.") : p.cm !== null && p.cm >= place.flood ? t(`viu ${decimal(p.km2)} km² alagados.`, `saw ${decimal(p.km2)} km² flooded.`) : t(`viu ${decimal(p.km2)} km² de baixada com água, do rio ou da chuva.`, `saw ${decimal(p.km2)} km² of low ground with water, from the river or from rain.`);
  const drawn = p.drawn === null || p.cm === null ? "" : waterAt(place, p.cm) === null ? t(" Nesse nível o mapa ainda não desenha água fora do leito.", " At that level the map does not draw any water outside the riverbed yet.") : t(` No mesmo chão, o mapa desenha ${decimal(p.drawn)} km².`, ` Over the same ground, the map draws ${decimal(p.drawn)} km².`);
  const apart = p.apart !== null && p.apart >= PUDDLE ? t(` Outros ${decimal(p.apart)} km² com água ficam longe do alcance do rio: deve ser chuva parada ou lavoura.`, ` Another ${decimal(p.apart)} km² with water lie out of the river’s reach: probably standing rainwater or crop fields.`) : "", sees = Math.round(p.sees * 100);
  return `${river} ${saw}${drawn}${apart} ${t(`O radar só enxerga ${sees}% do que uma cheia alcança aqui: não vê debaixo de árvores nem entre casas.`, `The radar sees only ${sees}% of what a flood reaches here: it cannot see under trees or between houses.`)} ${end}`;
};
const NO_GAUGES: State["gauges"] = [], NO_FILMS: Film[] = [], NO_POOLS: Pool[] = [], RANK = (g: Grade) => GRADES.indexOf(g);

const useGrades = (places: Place[], now: number) => useMemo(() => Object.fromEntries(places.map((p) => [p.slug, gradeOf(p, now)])) as Record<string, Grade>, [places, now]);

/** Whether a place has something to show in a view. */
const able = (p: Place, view: View) => (view === "rise" ? isStudied(p) : view === "past" ? p.floods.length > 0 : true);
/** The places of a view that the filter lets through, by river; which of them are nearest to a flood; and, when some are left out, the set of the ones that stay. */
function useSome(places: Place[], grades: Record<string, Grade>, view: View, filter: Filter) {
  return useMemo(() => {
    const close = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0)), open = places.filter((p) => able(p, view)), some = open.filter((p) => fits(p, grades, filter));
    const order = [...some].sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug]) || close(b) - close(a));
    const down = (all: Place[]) => [...all].sort((a, b) => BASINS.indexOf(a.basin) - BASINS.indexOf(b.basin) || a.order - b.order);
    return { open: down(open), order, some: down(some), nearest: order.filter((p, i) => (grades[p.slug] !== "blind" || p.old) && p.hours.length > 0 && order.findIndex((q) => q.gauge === p.gauge) === i).slice(0, 7), only: some.length < places.length ? new Set(some.map((p) => p.slug)) : null };
  }, [places, grades, view, filter]);
}

/** The water of now in the other places that are flooded. */
const useOthers = (places: Place[], grades: Record<string, Grade>, view: View, slug: string | null) => useMemo(() => {
  if (view !== "now") return [];
  const some = places.filter((p) => p.slug !== slug && grades[p.slug] === "flood" && waterAt(p, p.hours.at(-1)![1])), mine = places.find((p) => p.slug === slug)?.gauge;
  // Towns that share a gauge share the water.
  return some.filter((p, i) => p.gauge !== mine && some.findIndex((q) => q.gauge === p.gauge) === i).map((p): Pool => { const cm = p.hours.at(-1)![1]; return { slug: p.slug, cm, rest: Number(waterAt(p, cm)!.split("/")[1]), next: null }; });
}, [places, grades, view, slug]);

/** The floods of a gauge hour by hour, asked again with the rest: the one of today is still growing. */
function useFilms(gauge: string | null, read: number): Film[] {
  const [kept, setKept] = useState<Record<string, Film[]>>({});
  useEffect(() => {
    if (!gauge) return;
    let on = true;
    fetch(`/api/films?gauge=${gauge}`).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((f: Film[]) => { if (on) setKept((old) => ({ ...old, [gauge]: f })); }).catch(() => {});
    return () => { on = false; };
  }, [gauge, read]);
  return (gauge && kept[gauge]) || NO_FILMS;
}

/** The marks of the map. In the views about one place, `other` is the level it has there, not the one of now; in the ones about the whole state `said` has what is written at each place. */
function usePins(s: Say, places: Place[], grades: Record<string, Grade>, now: number, slug: string | null, other: number | null, said: Record<string, string> | null) {
  return useMemo(() => places.map((p) => (said ? { place: p, grade: (said[p.slug] ? "flood" : "none") as Grade, level: said[p.slug] ?? "" } : { place: p, grade: grades[p.slug], level: p.slug === slug ? (other === null ? s.t("sem leitura", "no reading") : s.metres(other)) : levelOf(s, p, now) })), [s, places, grades, now, slug, other, said]);
}
/** What the map of the whole state shows in the views of the past and of the simulation: each municipality in a red as strong as its share, and its number. */
function useWhole(s: Say, places: Place[], view: View, open: boolean, month: number | null, part: number) {
  return useMemo((): { heat: Heat | null; said: Record<string, string> | null; pools: Pool[]; only: Set<string> | null } => {
    const pool = (all: { place: Place; cm: number }[]) => all.filter((o, i) => waterAt(o.place, o.cm) && all.findIndex((q) => q.place.gauge === o.place.gauge) === i).map(({ place: p, cm }): Pool => ({ slug: p.slug, cm, rest: Number(waterAt(p, cm)!.split("/")[1]), next: null }));
    const { t, count, metres } = s;
    if (!open) return { heat: null, said: null, pools: NO_POOLS, only: null };
    if (view === "rise") {
      const hits = hitsAt(places, part).filter((h) => h.homes > 0);
      return { heat: { of: hits.map((h) => [h.place.slug, Math.min(1, Math.log10(h.homes) / 4.6)]), title: t("Casas alcançadas", "Homes reached"), low: t("dezenas", "tens"), high: t("dezenas de milhares", "tens of thousands") }, said: Object.fromEntries(hits.map((h) => [h.place.slug, count(h.homes)])), pools: pool(places.map((p) => ({ place: p, cm: levelAt(p, part / 100) }))), only: null };
    }
    if (month === null) { const most = Math.max(1, ...places.map((p) => p.floods.length)); return { heat: { of: places.filter((p) => p.floods.length).map((p) => [p.slug, p.floods.length / most]), title: t("Enchentes no registro", "Floods on record"), low: "1", high: String(most) }, said: {}, pools: NO_POOLS, only: null }; }
    // The worst flood of each town in that month.
    const worst = new Map<string, Old>(); for (const o of oldOf(places)) if (monthAt(o.flood.top) === month && overBy(o) > (worst.has(o.place.slug) ? overBy(worst.get(o.place.slug)!) : -1)) worst.set(o.place.slug, o);
    const all = [...worst.values()];
    return { heat: { of: all.map((o) => [o.place.slug, Math.min(1, 0.12 + overBy(o) / 1000)]), title: t("Pico acima da inundação", "Peak above the flood level"), low: t("pouco", "a little"), high: t("10 m ou mais", "10 m or more") }, said: Object.fromEntries(all.map((o) => [o.place.slug, metres(o.flood.peak)])), pools: pool(all.map((o) => ({ place: o.place, cm: o.flood.peak }))), only: new Set(worst.keys()) };
  }, [s, places, view, open, month, part]);
}

export function Dashboard({ first }: { first: State }) {
  const s = useSay(), { t, ago, dateIn, metres, momentIn, momentOf, monthOf, speedOf, upTo } = s, senses = sensesOf(s);
  const [state, setState] = useState(first), [now, setNow] = useState(first.read), [view, setView] = useState<View>("now"), [chosen, setChosen] = useState<string | null>(null), [lit, setLit] = useState<string | null>(null), [filter, setFilter] = useState(ALL), [drawn, setDrawn] = useState(false);
  const [tried, setTried] = useState<Record<string, number>>({}), [picked, setPicked] = useState<Record<string, number>>({}), [hour, setHour] = useState<number | null>(null), [playing, setPlaying] = useState(false), [month, setMonth] = useState<number | null>(null), [part, setPart] = useState(0), [wanted, setWanted] = useState<boolean | null>(null), [radar, setRadar] = useState(false);

  // The clock runs here, so that an old reading is seen growing old even when nothing new comes. It starts at once and so does the first
  // question: the page itself may have been kept for hours, and it must not pass for the river of now.
  useEffect(() => {
    let soon = 0;
    // Overdue readings are being asked for behind the answer: half a minute later they are there.
    const look = () => setNow(Date.now()), load = (again = true) => { fetch("/api/state").then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((s: State) => { setState((old) => (s.read >= old.read ? s : old)); look(); if (again && s.read - contactOf(s.places) > OVERDUE) soon = window.setTimeout(() => load(false), 30_000); }).catch(look); };
    const tick = setInterval(look, 30_000), ask = setInterval(() => load(), 300_000), start = setTimeout(() => { look(); load(); }, 0);
    return () => { clearInterval(tick); clearInterval(ask); clearTimeout(start); clearTimeout(soon); };
  }, []);

  // With no gauge at all the board would be empty: it shows the last thing known of each place, and says so, unless whoever looks asks for now.
  const contact = contactOf(state.places), out = now - contact >= 6 * 3_600_000, lastly = wanted ?? out, late = lastly ? lateOnes(state.places, now) : "", mute = lastly ? muteOnes(state.gauges, now) : "";
  const known = useMemo(() => byLast(state.places, late), [state.places, late]), gauges = useMemo(() => byLast(state.gauges, mute), [state.gauges, mute]);
  const still = holds(known, now), places = useMemo(() => held(known, still), [known, still]), grades = useGrades(places, now), { open: listed, some, nearest, only } = useSome(places, grades, view, filter), filtered = filter.basin !== null || filter.grade !== null;
  // With no town chosen every view is about the whole state, or about the river of the filter.
  const asked = places.find((p) => p.slug === chosen) ?? null, place = asked && able(asked, view) ? asked : null, slug = place?.slug ?? null;
  const last = place?.hours.at(-1)?.[1] ?? null, lastAt = place?.hours.at(-1)?.[0] ?? null, ahead = place ? mostOf(place) : null, level = place ? (tried[place.slug] ?? place.flood) : 0;

  // An old flood opens at its peak: what it reached is what people look for first.
  const floods = place?.floods ?? [], flood: Flood | null = view === "past" ? (floods.find((f) => f.start === picked[slug!]) ?? floods.reduce((a: Flood | null, f) => (a && a.peak >= f.peak ? a : f), null)) : null;
  const films = useFilms(view === "past" ? (place?.gauge ?? null) : null, state.read), film = flood ? filmOf(films, flood) : null, end = film ? film.came.length - 1 : 0, at = film ? Math.min(Math.max(0, hour ?? topOf(film)), end) : 0, seen = film && hour !== null ? lastSeen(film, at) : null;
  // A flood of five days and one of two months take about the same time to watch.
  const every = Math.max(1, Math.round(end / 170)), moments = film && flood && place ? momentsOf(s, film, flood, place, 8) : [], latest = moments.findLast((m) => m.i <= at && at - m.i <= Math.max(5, every * 8)), pace = film ? paceAt(film, at) : null;

  // Now: the water of this hour, and apart from it how far the forecast says it may go.
  const fresh = place ? isFresh(place, now) : false, coming = view === "now" && place && ahead !== null && ahead > (last ?? 0) ? ahead : null;
  const shown = !place ? null : view === "rise" ? level : view === "past" ? (film && hour !== null ? (seen?.cm ?? null) : flood!.peak) : fresh ? last : null;
  const told = shown === null ? "" : view === "now" ? `${place && speaks(place, now) ? t("Água agora", "Water now") : t("Água na última leitura", "Water at the last reading")}, ${t("com o rio em", "with the river at")} ${metres(shown)}` : `${t("Água com o rio em", "Water with the river at")} ${metres(shown)}`, great = flood && isGreat(flood) && EYES.includes(slug!);
  const near = useOthers(places, grades, view, slug), whole = useWhole(s, some, view, !place && (view === "rise" || view === "past"), month, part), others = view === "now" ? near : whole.pools, open_ = whole.only ?? only, kept = open_ && slug && !open_.has(slug) ? new Set([...open_, slug]) : open_;
  // What the radar saw goes over what the map draws at the level of that hour, so that one can be checked against the other.
  const pass = view === "now" && radar ? (place?.pass ?? null) : null;
  const water: Water = pass ? {
    cm: pass.cm, told: pass.cm === null ? "" : t(`Água que o mapa desenha com o rio em ${metres(pass.cm)}, como naquela hora`, `Water that the map draws with the river at ${metres(pass.cm)}, as it was at that hour`), others: [], next: null,
    ran: pass.km2 !== null && pass.km2 >= PUDDLE ? `/api/pass?place=${slug}&at=${pass.at}` : null, ranTold: t("Água que o radar viu fora do leito", "Water that the radar saw outside the riverbed"),
  } : {
    cm: shown, told, others, next: coming,
    ran: !place ? null : coming !== null ? waterAt(place, coming) : !flood || !drawnOf(place) ? null : great ? `${slug}/2024` : hour === null ? null : waterAt(place, flood.peak),
    ranTold: coming !== null ? t(`Até onde pode ir nas próximas ${hoursOf(place!)} horas, se o rio chegar a ${metres(coming)}`, `How far it may go in the next ${hoursOf(place!)} hours, if the river reaches ${metres(coming)}`) : !flood ? "" : great ? t("Onde os satélites viram água em maio de 2024", "Where the satellites saw water in May 2024") : t(`Até onde a água foi com o pico de ${metres(flood.peak)}, calculado pelo nível`, `How far the water went at the peak of ${metres(flood.peak)}, worked out from the level`),
  };
  const pins = usePins(s, places, grades, now, view === "now" && !pass?.cm ? null : slug, pass?.cm ?? shown, whole.said), heard = useMemo(() => gaugesOf(gauges, some, filter), [gauges, some, filter]);

  const move = (cm: number) => { if (slug) { setPlaying(false); setTried((t) => ({ ...t, [slug]: cm })); } };
  // Nothing plays by itself: a flood opens at its peak and the rivers at their highest, which is what people look for first.
  const rest = () => { setHour(null); setPlaying(false); };
  const watchFlood = (f: Flood) => { if (slug) { setPicked((old) => ({ ...old, [slug]: f.start })); rest(); } };
  const watchOld = (o: Old) => { setPicked((old) => ({ ...old, [o.place.slug]: o.flood.start })); setChosen(o.place.slug); rest(); };
  // From the whole state a town opens at what the state was showing there: the flood of that month, or the level that all the rivers were at.
  const choose = useCallback((next: string | null) => {
    const town = places.find((p) => p.slug === next); setChosen(next);
    if (town && !chosen && view === "rise") setTried((t) => ({ ...t, [town.slug]: levelAt(town, part / 100) }));
    if (town && !chosen && view === "past" && month !== null) { const then = town.floods.filter((f) => monthAt(f.top) === month); if (then.length) setPicked((old) => ({ ...old, [town.slug]: then.reduce((a, f) => (f.peak > a.peak ? f : a)).start })); }
    setHour(null); setPlaying(false);
  }, [view, places, chosen, month, part]);
  const close = () => { choose(null); if (view === "now") setFilter(ALL); };
  // One step back at a time: from the town to the state as it was, then the month, then the filter.
  const back = useCallback(() => { if (chosen) choose(null); else if (view === "past" && month !== null) setMonth(null); else setFilter(ALL); }, [view, chosen, choose, month]);
  const narrow = (next: Filter) => { setFilter(next); setPlaying(false); setHour(null); if (view === "now" || !asked || !fits(asked, grades, next)) setChosen(null); };
  // A town that the filter leaves out was asked for by name: the filter gives way.
  const pick = (next: string) => { const one = places.find((p) => p.slug === next)!; if (!fits(one, grades, filter)) setFilter(ALL); choose(next === chosen && view === "now" ? null : next); if (view === "score") setChosen(next); };
  const open = (next: View) => { const again = next === view, town = again ? null : asked; if (again) { setChosen(null); setMonth(null); } setView(next); setPlaying(false); setHour(null); if (next === "rise" && !town) setPart(100); if (next === "score" || view === "score") setDrawn(false); };

  const rolling = film !== null, top = place && isStudied(place) ? place.steps.at(-1)!.level : 0, low = place ? place.flood - 100 : 0;
  useEffect(() => {
    if (!playing || (!slug && view !== "rise") || (view === "past" && !rolling)) return;
    if (!slug) { const all = setInterval(() => setPart((p) => { if (p >= 100) { setPlaying(false); return 100; } return p + 1; }), 130); return () => clearInterval(all); }
    const step = view === "past"
      ? setInterval(() => setHour((i) => { const h = i ?? 0; if (h >= end) { setPlaying(false); return end; } return h < 0 ? h + 1 : Math.min(end, h + every); }), 150)
      : setInterval(() => setTried((t) => { const cm = t[slug] ?? low; if (cm >= top) { setPlaying(false); return t; } return { ...t, [slug]: Math.min(top, cm + 10) }; }), 130);
    return () => clearInterval(step);
  }, [playing, view, slug, end, every, rolling, top, low]);
  const climb = () => { if (!playing && slug && (level > top - 60 || !(slug in tried))) setTried((t) => ({ ...t, [slug]: low })); setPlaying(!playing); };
  const watch = () => { if (!playing && (hour === null || at >= end)) setHour(-3); setPlaying(!playing); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") back(); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [back]);

  const towns = { all: listed, near: some, grades, now, onChoose: pick, onLit: setLit };
  const board = useFresh([view, view === "score" ? "" : slug, filter.basin, filter.grade].join("|"), [asked?.slug, month, view === "past" && place ? flood?.start : ""].join("|"));
  const where = filter.basin ? basinsOf(s)[filter.basin] : null, list = some.map((p) => grades[p.slug]);
  return (
    <main ref={board} className={`board ${view} ${playing ? "playing" : ""}`} data-fresh="screen">
      <Rail view={view} places={listed} grades={grades} filter={filter} now={now} made={Math.max(0, ...state.places.map((p) => p.forecast?.made ?? 0))} chosen={place} lit={lit} onOpen={open} onFilter={narrow} onChoose={pick} onLit={setLit} />
      {view === "score" ? <Scores places={some} where={where} chosen={asked} towns={towns} onChoose={(next) => setChosen(next === chosen ? null : next)} onFlood={(o) => { setView("past"); setDrawn(false); setMonth(null); watchOld(o); }} onLit={setLit} /> : (
        <section className="stage">
          <div className="scene">
          <StateMap pins={pins} gauges={view === "now" ? heard : NO_GAUGES} now={now} water={water} heat={whole.heat} chosen={slug} lit={lit} only={kept} near={filtered && month === null} warnings={view === "now"} onChoose={(next) => (next ? choose(next) : back())} onWhole={() => { choose(null); setMonth(null); setFilter(ALL); }} onLit={setLit} onDrawn={setDrawn} />
          <Opening done={drawn} />
          <div className={`head ${pass ? "dusk" : ""}`} data-cover>
            {view === "now" && !place && <><h1>{filter.grade ? gradeIn(s, filter.grade, some.length) : summary(s, list)}</h1><p>{filter.grade ? senses[filter.grade] : (where ?? t("Rio Grande do Sul", "Rio Grande do Sul, Brazil"))}{filter.grade && where ? ` ${where}.` : ""}{!filter.grade && `, ${s.places(some.length)}`}</p>
              {(lastly || some.some((p) => p.hours.length > 0 && !speaks(p, now))) && <div className="seen" role="group" aria-label={t("Leitura que o painel mostra", "Reading that the dashboard shows")}><button type="button" aria-pressed={!lastly} onClick={() => setWanted(false)}>{t("Agora", "Now")}</button><button type="button" aria-pressed={lastly} onClick={() => setWanted(true)}>{t("Última leitura", "Last reading")}</button></div>}
              {out && <p className="since">{t("Sem contato com as réguas desde", "No contact with the gauges since")} {momentIn(contact)}, {ago(now - contact)}. {lastly ? t("O mapa mostra essa última leitura, e não o rio de agora.", "The map shows that last reading, and not the river right now.") : t("O painel procura de novo a cada hora.", "The dashboard tries again every hour.")}</p>}</>}
            {view === "now" && place && <button type="button" className="play" onClick={() => choose(null)}><Icon name="back" />{where ? t(`Voltar: ${where}`, `Back to: ${where}`) : t("Ver o estado todo", "See the whole state")}</button>}
            {view === "now" && place?.pass && <div className="seen" role="group" aria-label={t("O que o mapa mostra", "What the map shows")}><button type="button" aria-pressed={!radar} onClick={() => setRadar(false)}>{t("Agora", "Now")}</button><button type="button" aria-pressed={radar} onClick={() => setRadar(true)}>{t("Radar de", "Radar from")} {dateIn(place.pass.at)}</button></div>}
            {pass && <p className="since">{passed(s, place!, pass, now)}</p>}
            {view === "rise" && place && <Climb place={place} cm={level} playing={playing} onPlay={climb} />}
            {view === "rise" && !place && <ClimbAll places={some} part={part} playing={playing} onPlay={() => { if (!playing && part >= 100) setPart(0); setPlaying(!playing); }} />}
            {view === "past" && !place && <><h1>{month === null ? t("Onde mais inundou", "Where it flooded most") : monthName(s, month)}</h1><p>{month === null ? t("Enchentes no registro de cada cidade", "Floods on record in each town") : `${s.towns(whole.only?.size ?? 0)} ${whole.only?.size === 1 ? t("inundada", "flooded") : t("inundadas", "flooded")}`}{where ? `, ${where}` : ""}</p></>}
            {view === "past" && place && flood && <div className="climb"><header><p><strong>{place.name}</strong> {film && hour !== null ? (seen ? momentOf(seen.at) : t("antes da primeira leitura", "before the first reading")) : `${t("no pico de", "at the peak of")} ${monthOf(flood.top)}`}</p><b>{shown === null ? t("sem leitura", "no reading") : metres(shown)}</b>{film && <button type="button" className="play" onClick={watch}><Icon name={playing ? "pause" : "play"} />{playing ? t("Pausar", "Pause") : at >= end && hour !== null ? t("Ver de novo", "Play again") : t("Assistir", "Play")}</button>}</header>{film && hour !== null && <p className="event">{latest ? latest.text : pace === null ? t("sem leitura nesta hora", "no reading at this hour") : speedOf(pace)}</p>}</div>}
          </div>
          </div>
          <aside className="side">
            {view === "now" && (place ? <Now place={place} gauges={gauges} now={now} towns={towns} radar={radar} onRadar={() => setRadar(!radar)} onClose={close} /> : <Overview places={some} gauges={heard} now={now} onChoose={choose} onLit={setLit} onLast={() => setWanted(true)} />)}
            {view === "rise" && place && <Rise place={place} cm={level} towns={towns} onMove={move} onNow={() => move(Math.round((last ?? place.flood) / 10) * 10)} onClose={close} />}
            {view === "past" && place && flood && <PastSide film={film} flood={flood} place={place} towns={towns} at={hour === null ? null : at} onHour={(h) => { setPlaying(false); setHour(h); }} onFlood={watchFlood} onAll={close} />}
            {view === "rise" && !place && <RiseAll places={some} part={part} where={where} onPart={(p) => { setPlaying(false); setPart(p); }} onOpen={choose} onLit={setLit} />}
            {view === "past" && !place && <OldFloods places={some} wet={new Set(places.filter((p) => grades[p.slug] === "flood").map((p) => p.slug))} month={month} where={where} onMonth={setMonth} onOpen={watchOld} onLit={setLit} />}
          </aside>
          <section className="strip">
            {view === "now" && place && <><h3>{lastAt !== null && now - lastAt > 24 * 3_600_000 ? t(`Os 3 dias até a última leitura em ${place.name}`, `The 3 days up to the last reading in ${place.name}`) : t(`Últimos 3 dias e próximas ${hoursOf(place)} horas em ${place.name}`, `Last 3 days and next ${hoursOf(place)} hours in ${place.name}`)}{isSparse(place.hours) ? <small>{t("esta régua só está mandando duas leituras por dia", "this gauge is sending only two readings a day")}</small> : t(null, <small>local time, UTC−3</small>)}</h3><Flow hours={place.hours} forecast={place.forecast} flood={place.flood} alert={place.alert} now={now} name={place.name} /></>}
            {view === "now" && !place && <><h3>{t("Mais perto de inundar", "Closest to flooding")}<small>{nearest.some((p) => now - p.hours.at(-1)![0] > 24 * 3_600_000) ? t("3 dias até a última leitura e a previsão", "3 days up to the last reading, and the forecast") : t("últimos 3 dias e a previsão", "last 3 days and the forecast")}</small></h3>{nearest.length === 0 && <p className="empty">{t("Os gráficos voltam com a próxima leitura.", "The charts come back with the next reading.")}</p>}<div className="smalls" style={{ "--n": Math.max(1, nearest.length) } as React.CSSProperties}>{nearest.map((p) => { const cm = p.hours.at(-1)![1], most = mostOf(p); return <button key={p.slug} type="button" onClick={() => choose(p.slug)} onPointerEnter={() => setLit(p.slug)} onPointerLeave={() => setLit(null)}><span>{p.name}</span><b>{metres(cm)}</b><em className={cm >= p.flood ? "over" : ""}>{cm >= p.flood ? `${metres(cm - p.flood)} ${t("acima", "above")}` : t(`faltam ${metres(p.flood - cm)}`, `${metres(p.flood - cm)} below`)}{speaks(p, now) ? "" : `, ${ago(now - p.hours.at(-1)![0])}`}</em>{most !== null && <em className={most >= p.flood ? "over" : ""}>{upTo(metres(most))}</em>}<Small hours={p.hours} forecast={p.forecast} flood={p.flood} usual={p.usual} now={now} days /></button>; })}</div></>}
            {view === "rise" && place && <><h3>{t("Casas alcançadas conforme o rio sobe", "Homes reached as the river rises")}</h3><Homes place={place} cm={level} onMove={move} /></>}
            {view === "rise" && !place && <><h3>{t("Casas alcançadas com todos os rios subindo juntos", "Homes reached with all the rivers rising together")}<small>{t("do nível de inundação até a maior enchente de cada um", "from the flood level to the greatest flood of each one")}</small></h3><RiseAllChart places={some} part={part} onPart={(p) => { setPlaying(false); setPart(p); }} /></>}
            {view === "past" && !place && <><h3>{t("Enchentes mês a mês", "Floods month by month")}<small>{t("clique num mês para ver quem inundou", "click a month to see where it flooded")}</small></h3><Months places={some} month={month} onMonth={setMonth} /></>}
            {view === "past" && place && flood && (
              <div className="record-and-film">
                <div><h3>{s.floods(floods.length)} {t("em", "in")} {place.name}<small>{floods.length > 1 ? t("clique em outra para ver", "click another one to see it") : t("a única no registro", "the only one on record")}</small></h3><Ages place={place} chosen={flood} onChoose={watchFlood} /></div>
                <div>{film ? <><h3 className="lines"><i className="came" />{t("medido na régua", "measured at the gauge")}{film.middle && <><i className="told" />{t("provável, dito 12 horas mais cedo", "likely, as told 12 hours earlier")}<i className="fan" />{t("até onde podia chegar", "how high it could get")}</>}</h3><PastChart film={film} place={place} moments={moments} at={hour === null ? null : at} title={monthOf(flood.top)} onAt={(i) => { setPlaying(false); setHour(i); }} /></> : null}</div>
              </div>
            )}
          </section>
        </section>
      )}
    </main>
  );
}
