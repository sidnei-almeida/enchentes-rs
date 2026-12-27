"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ALL, BASINS, fits, gaugesOf, type Filter } from "@/lib/filter";
import { lastSeen, momentsOf, paceAt, topOf } from "@/lib/film";
import { metres, momentOf, speedOf } from "@/lib/format";
import { drawnOf, gradeOf, GRADES, hoursOf, isFresh, isStudied, levelOf, MEANS, mostOf, NAMES, share, summary, thingsOf, waterAt, type Grade } from "@/lib/risk";
import type { Film, Flood, Place, State } from "@/lib/types";
import type { Pool } from "@/lib/water";
import { Flow, Small } from "./Flow";
import { Homes } from "./Homes";
import { Icon } from "./Icon";
import { Opening } from "./Emblem";
import { Overview } from "./Overview";
import { filmOf, isGreat, monthOf, PastChart, PastSide, Record as Ages } from "./PastFlood";
import { Rail, type View } from "./Rail";
import { Scores } from "./Scores";
import { Climb, Now, Rise } from "./Side";
import type { Water } from "./StateMap";

const StateMap = dynamic(() => import("./StateMap").then((m) => m.StateMap), { ssr: false, loading: () => <div className="map" /> });
/** Their levels are of now: the other views show other hours. */
const EYES = ["mucum", "encantado", "estrela", "lajeado", "sao-sebastiao-do-cai", "montenegro"]; // the flood of 2024 as the satellites saw it
const NO_GAUGES: State["gauges"] = [], NO_FILMS: Film[] = [], ALONG = Object.keys(BASINS), RANK = (g: Grade) => GRADES.indexOf(g);

const useGrades = (places: Place[], now: number) => useMemo(() => Object.fromEntries(places.map((p) => [p.slug, gradeOf(p, now)])) as Record<string, Grade>, [places, now]);

/** Whether a place has something to show in a view. */
const able = (p: Place, view: View) => (view === "rise" ? isStudied(p) : view === "past" ? p.floods.length > 0 : true);
/** The places of a view that the filter lets through, by river; which of them are nearest to a flood; and, when some are left out, the set of the ones that stay. */
function useSome(places: Place[], grades: Record<string, Grade>, view: View, filter: Filter) {
  return useMemo(() => {
    const close = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0)), open = places.filter((p) => able(p, view)), some = open.filter((p) => fits(p, grades, filter));
    const order = [...some].sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug]) || close(b) - close(a));
    const down = (all: Place[]) => [...all].sort((a, b) => ALONG.indexOf(a.basin) - ALONG.indexOf(b.basin) || a.order - b.order);
    return { open: down(open), order, some: down(some), nearest: order.filter((p, i) => grades[p.slug] !== "blind" && order.findIndex((q) => q.gauge === p.gauge) === i).slice(0, 7), only: some.length < places.length ? new Set(some.map((p) => p.slug)) : null };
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

/** The marks of the map. In the views about one place, `other` is the level it has there, not the one of now. */
function usePins(places: Place[], grades: Record<string, Grade>, now: number, slug: string | null, other: number | null) {
  return useMemo(() => places.map((p) => ({ place: p, grade: grades[p.slug], level: p.slug === slug ? (other === null ? "sem leitura" : metres(other)) : levelOf(p, now) })), [places, grades, now, slug, other]);
}

export function Dashboard({ first }: { first: State }) {
  const [state, setState] = useState(first), [now, setNow] = useState(first.read), [view, setView] = useState<View>("now"), [chosen, setChosen] = useState<string | null>(null), [lit, setLit] = useState<string | null>(null), [filter, setFilter] = useState(ALL), [drawn, setDrawn] = useState(false);
  const [tried, setTried] = useState<Record<string, number>>({}), [picked, setPicked] = useState<Record<string, number>>({}), [hour, setHour] = useState<number | null>(null), [playing, setPlaying] = useState(false);

  // The clock runs here, so that an old reading is seen growing old even when nothing new comes. It starts at once and so does the first
  // question: the page itself may have been kept for hours, and it must not pass for the river of now.
  useEffect(() => {
    const look = () => setNow(Date.now()), load = () => { fetch("/api/state").then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((s: State) => { setState((old) => (s.read >= old.read ? s : old)); look(); }).catch(look); };
    const tick = setInterval(look, 30_000), ask = setInterval(load, 300_000), start = setTimeout(() => { look(); load(); }, 0);
    return () => { clearInterval(tick); clearInterval(ask); clearTimeout(start); };
  }, []);

  const { places, gauges } = state, grades = useGrades(places, now), { open: listed, order, some, nearest, only } = useSome(places, grades, view, filter), filtered = filter.basin !== null || filter.grade !== null;
  // The views about one place always have one: the chosen, or the first of the filter.
  const asked = places.find((p) => p.slug === chosen) ?? null, place = view === "now" || view === "score" || (asked && able(asked, view)) ? asked : ((filtered ? order[0] : null) ?? places.find((p) => p.slug === "mucum")!), slug = place?.slug ?? null;
  const last = place?.hours.at(-1)?.[1] ?? null, ahead = place ? mostOf(place) : null, level = place ? (tried[place.slug] ?? place.flood) : 0;

  // An old flood opens at its peak: what it reached is what people look for first.
  const floods = place?.floods ?? [], flood: Flood | null = view === "past" ? (floods.find((f) => f.start === picked[slug!]) ?? floods.reduce((a: Flood | null, f) => (a && a.peak >= f.peak ? a : f), null)) : null;
  const films = useFilms(view === "past" ? (place?.gauge ?? null) : null, state.read), film = flood ? filmOf(films, flood) : null, end = film ? film.came.length - 1 : 0, at = film ? Math.min(Math.max(0, hour ?? topOf(film)), end) : 0, seen = film && hour !== null ? lastSeen(film, at) : null;
  // A flood of five days and one of two months take about the same time to watch.
  const every = Math.max(1, Math.round(end / 170)), moments = film && flood && place ? momentsOf(film, flood, place, 8) : [], latest = moments.findLast((m) => m.i <= at && at - m.i <= Math.max(5, every * 8)), pace = film ? paceAt(film, at) : null;

  // Now: the water of this hour, and apart from it how far the forecast says it may go.
  const fresh = place ? isFresh(place, now) : false, coming = view === "now" && place && ahead !== null && ahead > (last ?? 0) ? ahead : null;
  const shown = !place ? null : view === "rise" ? level : view === "past" ? (film && hour !== null ? (seen?.cm ?? null) : flood!.peak) : fresh ? last : null;
  const told = shown === null ? "" : view === "now" ? `Água agora, com o rio em ${metres(shown)}` : `Água com o rio em ${metres(shown)}`, great = flood && isGreat(flood) && EYES.includes(slug!);
  const others = useOthers(places, grades, view, slug);
  const water: Water = {
    cm: shown, told, others, next: coming,
    ran: !place ? null : coming !== null ? waterAt(place, coming) : !flood || !drawnOf(place) ? null : great ? `${slug}/2024` : hour === null ? null : waterAt(place, flood.peak),
    ranTold: coming !== null ? `Até onde pode ir nas próximas ${hoursOf(place!)} horas, se o rio chegar a ${metres(coming)}` : !flood ? "" : great ? "Onde os satélites viram água em maio de 2024" : `Até onde a água foi com o pico de ${metres(flood.peak)}, calculado pelo nível`,
  };
  const pins = usePins(places, grades, now, view === "now" ? null : slug, shown), heard = useMemo(() => gaugesOf(gauges, some, filter), [gauges, some, filter]);
  // Another town is on screen than the one chosen before: say so, or it looks like a mistake.
  const instead = asked && place && asked !== place ? `${asked.name} ainda não tem ${view === "rise" ? "estudo de onde a água chega" : "enchente no registro"}. Mostrando ${place.name}; escolha outra cidade na lista.` : null;

  const move = (cm: number) => { if (slug) { setPlaying(false); setTried((t) => ({ ...t, [slug]: cm })); } };
  // The film starts by itself, from a few beats before its first hour: the map has to get to the town first.
  const roll = useCallback((beats: number) => { const still = matchMedia("(prefers-reduced-motion: reduce)").matches; setHour(still ? null : -beats); setPlaying(!still); }, []);
  const watchFlood = (f: Flood) => { if (slug) { setPicked((old) => ({ ...old, [slug]: f.start })); roll(5); } };
  // In the views about one place a click on the empty map has nothing to clear.
  const choose = useCallback((next: string | null) => { if (next || view === "now") { setChosen(next); if (view === "past") roll(16); else { setHour(null); setPlaying(false); } } }, [view, roll]);
  const close = () => { setView("now"); setChosen(null); setHour(null); setPlaying(false); setFilter(ALL); };
  // One step back at a time: from the town to its river, and from there to the state.
  const back = useCallback(() => { if (view === "now" && chosen) choose(null); else if (view === "now") setFilter(ALL); }, [view, chosen, choose]);
  const narrow = (next: Filter) => { setFilter(next); setPlaying(false); setHour(null); if (view === "now" || !asked || !fits(asked, grades, next)) setChosen(null); };
  // A town that the filter leaves out was asked for by name: the filter gives way.
  const pick = (next: string) => { const one = places.find((p) => p.slug === next)!; if (!fits(one, grades, filter)) setFilter(ALL); choose(next === chosen && view === "now" ? null : next); if (view === "score") setChosen(next); };
  const open = (next: View) => { setView(next); setPlaying(false); setHour(null); if (next === "past") roll(16); if (next === "score" || view === "score") setDrawn(false); };

  const rolling = film !== null, top = place && isStudied(place) ? place.steps.at(-1)!.level : 0, low = place ? place.flood - 100 : 0;
  useEffect(() => {
    if (!playing || !slug || (view === "past" && !rolling)) return;
    const step = view === "past"
      ? setInterval(() => setHour((i) => { const h = i ?? 0; if (h >= end) { setPlaying(false); return end; } return h < 0 ? h + 1 : Math.min(end, h + every); }), 150)
      : setInterval(() => setTried((t) => { const cm = t[slug] ?? low; if (cm >= top) { setPlaying(false); return t; } return { ...t, [slug]: Math.min(top, cm + 10) }; }), 110);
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
  const where = filter.basin ? BASINS[filter.basin] : null, list = some.map((p) => grades[p.slug]);
  return (
    <main className={`board ${view}`}>
      <Rail view={view} places={listed} grades={grades} filter={filter} now={now} made={Math.max(0, ...places.map((p) => p.forecast?.made ?? 0))} chosen={place} lit={lit} onOpen={open} onFilter={narrow} onChoose={pick} onLit={setLit} />
      {view === "score" ? <Scores places={some} where={where} chosen={chosen} onChoose={(s) => { setChosen(s); open("now"); }} onLit={setLit} /> : (
        <section className="stage">
          <div className="scene">
          <StateMap pins={pins} gauges={view === "now" ? heard : NO_GAUGES} now={now} water={water} chosen={slug} lit={lit} only={only} near={filtered} warnings={view === "now"} onChoose={(next) => (next ? choose(next) : back())} onWhole={() => { choose(null); setFilter(ALL); }} onLit={setLit} onDrawn={setDrawn} />
          <Opening done={drawn} />
          <div className="head" data-cover>
            {view === "now" && !place && <><h1>{filter.grade ? `${NAMES[filter.grade]} em ${some.length} ${some.length === 1 ? "lugar" : "lugares"}` : summary(list).split(", ")[0]}</h1><p>{filter.grade ? MEANS[filter.grade] : (where ?? "Rio Grande do Sul")}{filter.grade && where ? ` ${where}.` : ""}{!filter.grade && `, ${some.length} ${some.length === 1 ? "lugar" : "lugares"}`}</p></>}
            {view === "now" && place && <button type="button" className="play" onClick={() => choose(null)}><Icon name="back" />{where ? `Voltar: ${where}` : "Ver o estado todo"}</button>}
            {view === "rise" && place && <Climb place={place} cm={level} playing={playing} note={instead} onPlay={climb} />}
            {view === "past" && place && flood && <div className="climb"><header><p><strong>{place.name}</strong> {film && hour !== null ? (seen ? momentOf(seen.at) : "antes da primeira leitura") : `no pico de ${monthOf(flood)}`}</p><b>{shown === null ? "sem leitura" : metres(shown)}</b>{film && <button type="button" className="play" onClick={watch}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : at >= end && hour !== null ? "Ver de novo" : "Assistir"}</button>}</header>{film && hour !== null && <p className="event">{latest ? latest.text : pace === null ? "sem leitura nesta hora" : speedOf(pace)}</p>}{instead && <p className="note">{instead}</p>}</div>}
          </div>
          </div>
          <aside className="side">
            {view === "now" && (place ? <Now place={place} gauges={gauges} now={now} towns={towns} onClose={close} /> : <Overview places={some} gauges={heard} now={now} onChoose={choose} onLit={setLit} />)}
            {view === "rise" && place && <Rise place={place} cm={level} towns={towns} onMove={move} onNow={() => move(Math.round((last ?? place.flood) / 10) * 10)} onClose={close} />}
            {view === "past" && place && flood && <PastSide film={film} flood={flood} place={place} towns={towns} at={hour === null ? null : at} onHour={(h) => { setPlaying(false); setHour(h); }} onFlood={watchFlood} onClose={close} />}
          </aside>
          <section className="strip">
            {view === "now" && place && <><h3>Últimos 3 dias e próximas {hoursOf(place)} horas em {place.name}</h3><Flow hours={place.hours} forecast={place.forecast} flood={place.flood} alert={place.alert} now={now} name={place.name} /></>}
            {view === "now" && !place && <><h3>Mais perto de inundar<small>últimos 3 dias e a previsão</small></h3>{nearest.length === 0 && <p className="empty">Nenhuma régua deste filtro com leitura recente.</p>}<div className="smalls" style={{ "--n": Math.max(1, nearest.length) } as React.CSSProperties}>{nearest.map((p) => { const cm = p.hours.at(-1)![1], most = mostOf(p); return <button key={p.slug} type="button" onClick={() => choose(p.slug)} onPointerEnter={() => setLit(p.slug)} onPointerLeave={() => setLit(null)}><span>{p.name}</span><b>{metres(cm)}</b><em className={cm >= p.flood ? "over" : ""}>{cm >= p.flood ? `${metres(cm - p.flood)} acima` : `faltam ${metres(p.flood - cm)}`}</em>{most !== null && <em className={most >= p.flood ? "over" : ""}>até {metres(most)}</em>}<Small hours={p.hours} forecast={p.forecast} flood={p.flood} usual={p.usual} now={now} days /></button>; })}</div></>}
            {view === "rise" && place && <><h3>{thingsOf(place) === "casas" ? "Casas" : "Construções"} alcançadas conforme o rio sobe</h3><Homes place={place} cm={level} onMove={move} /></>}
            {view === "past" && place && flood && (
              <div className="record-and-film">
                <div><h3>{floods.length} enchentes no registro<small>acima do nível de inundação</small></h3><Ages place={place} chosen={flood} onChoose={watchFlood} /></div>
                <div>{film ? <><h3 className="lines"><i className="came" />medido na régua{film.middle && <><i className="told" />provável, dito 12 horas mais cedo<i className="fan" />até onde podia chegar</>}</h3><PastChart film={film} place={place} moments={moments} at={hour === null ? null : at} title={monthOf(flood)} onAt={(i) => { setPlaying(false); setHour(i); }} /></> : null}</div>
              </div>
            )}
          </section>
        </section>
      )}
    </main>
  );
}
