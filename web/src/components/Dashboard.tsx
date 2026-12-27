"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { metres, momentOf } from "@/lib/format";
import { drawnOf, gradeOf, GRADES, hoursOf, isFresh, isStudied, levelOf, mostOf, share, summary, thingsOf, waterAt, type Grade } from "@/lib/risk";
import type { Film, Flood, Place, State } from "@/lib/types";
import type { Pool } from "@/lib/water";
import { Lights } from "./chart";
import { Flow, Small } from "./Flow";
import { Homes } from "./Homes";
import { Icon } from "./Icon";
import { Num } from "./Num";
import { Overview, Tally } from "./Overview";
import { filmOf, isGreat, lastSeen, monthOf, PastChart, PastSide, Record as Ages, topOf } from "./PastFlood";
import { BASINS, Rail, type View } from "./Rail";
import { Scores } from "./Scores";
import { Climb, Now, Rise } from "./Side";
import type { Water } from "./StateMap";

const StateMap = dynamic(() => import("./StateMap").then((m) => m.StateMap), { ssr: false, loading: () => <div className="map" /> });
/** Their levels are of now: the other views show other hours. */
const EYES = ["mucum", "encantado", "estrela", "lajeado", "sao-sebastiao-do-cai", "montenegro"]; // the flood of 2024 as the satellites saw it
const NO_GAUGES: State["gauges"] = [], NO_FILMS: Film[] = [], ALONG = Object.keys(BASINS), RANK = (g: Grade) => GRADES.indexOf(g);

const useGrades = (places: Place[], now: number) => useMemo(() => Object.fromEntries(places.map((p) => [p.slug, gradeOf(p, now)])) as Record<string, Grade>, [places, now]);

/** The list of a view: who has a warning first, then the others by river. One of the views needs the study of each level. */
function useSorted(places: Place[], grades: Record<string, Grade>, view: View) {
  return useMemo(() => {
    const close = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0)), order = [...places].sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug]) || close(b) - close(a)), listed = view === "rise" ? order.filter(isStudied) : view === "past" ? order.filter((p) => p.floods.length) : order;
    const calling = view === "now" ? order.filter((p) => !["none", "blind"].includes(grades[p.slug])) : [];
    return { calling, quiet: listed.filter((p) => !calling.includes(p)).sort((a, b) => ALONG.indexOf(a.basin) - ALONG.indexOf(b.basin) || a.order - b.order), nearest: order.filter((p, i) => grades[p.slug] !== "blind" && order.findIndex((q) => q.gauge === p.gauge) === i).slice(0, 7) };
  }, [places, grades, view]);
}

/** In the views about one place, the ones that have something to show there. */
const useOnly = (places: Place[], view: View) => useMemo(() => (view === "rise" ? new Set(places.filter(isStudied).map((p) => p.slug)) : view === "past" ? new Set(places.filter((p) => p.floods.length).map((p) => p.slug)) : null), [places, view]);

/** The water of now in the other places that are flooded. */
const useOthers = (places: Place[], grades: Record<string, Grade>, view: View, slug: string | null) => useMemo(() => {
  if (view !== "now") return [];
  const some = places.filter((p) => p.slug !== slug && grades[p.slug] === "flood" && waterAt(p, p.hours.at(-1)![1])), mine = places.find((p) => p.slug === slug)?.gauge;
  // Towns that share a gauge share the water.
  return some.filter((p, i) => p.gauge !== mine && some.findIndex((q) => q.gauge === p.gauge) === i).map((p): Pool => { const cm = p.hours.at(-1)![1]; return { slug: p.slug, cm, rest: Number(waterAt(p, cm)!.split("/")[1]), next: null }; });
}, [places, grades, view, slug]);

/** The marks of the map. In the views about one place, `other` is the level it has there, not the one of now. */
function usePins(places: Place[], grades: Record<string, Grade>, now: number, slug: string | null, other: number | null) {
  return useMemo(() => places.map((p) => ({ place: p, grade: grades[p.slug], level: p.slug === slug ? (other === null ? "sem leitura" : metres(other)) : levelOf(p, now) })), [places, grades, now, slug, other]);
}

export function Dashboard({ first }: { first: State }) {
  const [state, setState] = useState(first), [films, setFilms] = useState(NO_FILMS), [now, setNow] = useState(first.read), [view, setView] = useState<View>("now"), [chosen, setChosen] = useState<string | null>(null), [lit, setLit] = useState<string | null>(null);
  const [tried, setTried] = useState<Record<string, number>>({}), [picked, setPicked] = useState<Record<string, number>>({}), [hour, setHour] = useState<number | null>(null), [playing, setPlaying] = useState(false);

  // The clock runs here, so that an old reading is seen growing old even when nothing new comes. It starts at once and so does the first
  // question: the page itself may have been kept for hours, and it must not pass for the river of now.
  useEffect(() => {
    const look = () => setNow(Date.now()), load = () => { fetch("/api/state").then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((s: State) => { setState((old) => (s.read >= old.read ? s : old)); look(); }).catch(look); };
    const tick = setInterval(look, 30_000), ask = setInterval(load, 300_000), start = setTimeout(() => { look(); load(); }, 0);
    fetch("/map/films.json").then((r) => (r.ok ? r.json() : NO_FILMS)).then(setFilms).catch(() => {});
    return () => { clearInterval(tick); clearInterval(ask); clearTimeout(start); };
  }, []);

  const { places, gauges } = state, by = (slug: string | null) => places.find((p) => p.slug === slug) ?? null, asked = by(chosen);
  const place = view === "rise" ? (asked && isStudied(asked) ? asked : by("mucum")) : view === "past" ? (asked?.floods.length ? asked : by("mucum")) : asked, slug = place?.slug ?? null;
  const grades = useGrades(places, now);
  const last = place?.hours.at(-1)?.[1] ?? null, ahead = place ? mostOf(place) : null, level = place ? (tried[place.slug] ?? place.flood) : 0;

  // An old flood opens at its peak: what it reached is what people look for first.
  const floods = place?.floods ?? [], flood: Flood | null = view === "past" ? (floods.find((f) => f.start === picked[slug!]) ?? floods.reduce((a: Flood | null, f) => (a && a.peak >= f.peak ? a : f), null)) : null;
  const film = place && flood ? filmOf(films, places, place, flood) : null, end = film ? film.came.length - 1 : 0, at = film ? Math.min(hour ?? topOf(film), end) : 0, seen = film && hour !== null ? lastSeen(film, at) : null;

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
  const pins = usePins(places, grades, now, view === "now" ? null : slug, shown), { calling, quiet, nearest } = useSorted(places, grades, view), only = useOnly(places, view);
  // Another town is on screen than the one chosen before: say so, or it looks like a mistake.
  const instead = asked && place && asked !== place ? `${asked.name} ainda não tem ${view === "rise" ? "estudo de onde a água chega" : "enchente no registro"}. Mostrando ${place.name}; escolha outra cidade na lista.` : null;

  const move = (cm: number) => { if (slug) { setPlaying(false); setTried((t) => ({ ...t, [slug]: cm })); } };
  // In the views about one place a click on the empty map has nothing to clear.
  const choose = useCallback((next: string | null) => { if (next || view === "now") { setChosen(next); setHour(null); setPlaying(false); } }, [view]);
  const open = (next: View) => { setView(next); setPlaying(false); setHour(null); };

  const top = place && isStudied(place) ? place.steps.at(-1)!.level : 0, low = place ? place.flood - 100 : 0;
  useEffect(() => {
    if (!playing || !slug) return;
    const step = view === "past"
      ? setInterval(() => setHour((i) => { if ((i ?? 0) >= end) { setPlaying(false); return i; } return (i ?? 0) + 1; }), 160)
      : setInterval(() => setTried((t) => { const cm = t[slug] ?? low; if (cm >= top) { setPlaying(false); return t; } return { ...t, [slug]: Math.min(top, cm + 10) }; }), 110);
    return () => clearInterval(step);
  }, [playing, view, slug, end, top, low]);
  const climb = () => { if (!playing && slug && (level > top - 60 || !(slug in tried))) setTried((t) => ({ ...t, [slug]: low })); setPlaying(!playing); };
  const watch = () => { if (!playing && (hour === null || at >= end)) setHour(0); setPlaying(!playing); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && view === "now") setChosen(null); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [view]);

  const list = places.map((p) => grades[p.slug]), go = (next: string) => choose(next === chosen && view === "now" ? null : next);
  return (
    <main className={`board ${view}`}>
      <Lights />
      <Rail view={view} calling={calling} quiet={quiet} grades={grades} now={now} made={Math.max(0, ...places.map((p) => p.forecast?.made ?? 0))} chosen={slug} lit={lit} onOpen={open} onChoose={go} onLit={setLit} />
      {view === "score" ? <Scores places={quiet} chosen={chosen} onChoose={(s) => { setChosen(s); setView("now"); }} /> : (
        <section className="stage">
          <StateMap pins={pins} gauges={view === "now" ? gauges : NO_GAUGES} now={now} water={water} chosen={slug} lit={lit} only={only} warnings={view === "now"} onChoose={choose} onLit={setLit} />
          <div className="head" data-cover>
            {view === "now" && !place && <><h1>{summary(list).split(", ")[0]}</h1><Tally grades={list} /></>}
            {view === "now" && place && <button type="button" className="play" onClick={() => choose(null)}><Icon name="back" />Ver o estado todo</button>}
            {view === "rise" && place && <Climb place={place} cm={level} playing={playing} note={instead} onPlay={climb} />}
            {view === "past" && place && flood && <div className="climb"><header><p><strong>{place.name}</strong> {film && hour !== null ? (seen ? momentOf(seen.at) : "antes da primeira leitura") : `no pico de ${monthOf(flood)}`}</p><b><Num runs>{shown === null ? "sem leitura" : metres(shown)}</Num></b>{film && <button type="button" className="play" onClick={watch}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : "Assistir"}</button>}</header>{instead && <p className="note">{instead}</p>}</div>}
          </div>
          <aside className="panel side" data-cover>
            {view === "now" && (place ? <Now place={place} gauges={gauges} now={now} /> : <Overview places={places} gauges={gauges} now={now} onChoose={setChosen} />)}
            {view === "rise" && place && <Rise place={place} cm={level} onMove={move} onNow={() => move(Math.round((last ?? place.flood) / 10) * 10)} />}
            {view === "past" && place && flood && <PastSide film={film} flood={flood} place={place} at={hour === null ? null : at} />}
          </aside>
          <section className="panel strip" data-cover>
            {view === "now" && place && <><h3>Últimos 3 dias e próximas {hoursOf(place)} horas em {place.name}</h3><Flow hours={place.hours} forecast={place.forecast} flood={place.flood} alert={place.alert} now={now} name={place.name} /></>}
            {view === "now" && !place && <><h3>Os sete mais perto de inundar<small>3 dias e a previsão</small></h3>{nearest.length === 0 && <p className="empty">Nenhuma régua com leitura recente e previsão em dia.</p>}<div className="smalls">{nearest.map((p) => <button key={p.slug} type="button" onClick={() => setChosen(p.slug)} onPointerEnter={() => setLit(p.slug)} onPointerLeave={() => setLit(null)}><span>{p.name}</span><b><Num>{metres(p.hours.at(-1)![1])}</Num></b><em className={p.hours.at(-1)![1] >= p.flood ? "over" : ""}>{p.hours.at(-1)![1] >= p.flood ? `${metres(p.hours.at(-1)![1] - p.flood)} acima` : `faltam ${metres(p.flood - p.hours.at(-1)![1])}`}</em><Small hours={p.hours} forecast={p.forecast} flood={p.flood} usual={p.usual} now={now} /></button>)}</div></>}
            {view === "rise" && place && <><h3>{thingsOf(place) === "casas" ? "Casas" : "Construções"} alcançadas conforme o rio sobe</h3><Homes place={place} cm={level} onMove={move} /></>}
            {view === "past" && place && flood && (
              <div className="record-and-film">
                <div><h3>{floods.length} enchentes no registro<small>acima do nível de inundação</small></h3><Ages place={place} chosen={flood} hasFilm={(f) => filmOf(films, places, place, f) !== null} onChoose={(f) => { setPicked((old) => ({ ...old, [place.slug]: f.start })); setHour(null); setPlaying(false); }} /></div>
                <div>{film ? <><h3 className="lines"><i className="came" />medido na régua<i className="told" />provável, dito 12 horas mais cedo<i className="fan" />até onde podia chegar</h3><PastChart film={film} place={place} at={hour === null ? null : at} title={monthOf(flood)} onAt={(i) => { setPlaying(false); setHour(i); }} /></> : <p className="empty">Desta enchente há só o pico: {metres(flood.peak)}. {films.some((f) => f.slug === place.slug) ? "A previsão hora a hora existe a partir de 2022." : "A previsão hora a hora das enchentes antigas existe, por enquanto, só nos vales do Taquari e do Caí."}</p>}</div>
              </div>
            )}
          </section>
        </section>
      )}
    </main>
  );
}
