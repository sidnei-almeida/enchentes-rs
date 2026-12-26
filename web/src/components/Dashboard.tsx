"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ago, metres, month } from "@/lib/format";
import { gradeOf, GRADES, hoursOf, isStudied, levelOf, mostOf, share, summary, type Grade } from "@/lib/risk";
import type { Place, State } from "@/lib/types";
import { Flow, Small } from "./Flow";
import { Homes } from "./Homes";
import { lastSeen, PastChart, PastSide } from "./PastFlood";
import { Scores } from "./Scores";
import { Badge, Now, Overview, Rise } from "./Side";
import { Scroll } from "./ui";

const StateMap = dynamic(() => import("./StateMap").then((m) => m.StateMap), { ssr: false, loading: () => <div className="map" /> });
const VIEWS = { now: "Situação", rise: "Se o rio subir", past: "Enchentes passadas", score: "Acertos" };
type View = keyof typeof VIEWS;
/** The places with a study of what each level reaches. */
const STUDIED = new Set(["mucum", "encantado", "lajeado", "estrela", "nova-palmira", "sao-sebastiao-do-cai", "montenegro"]);
/** Their levels are of now: the other views show other hours. */
const NO_GAUGES: State["gauges"] = [];
const RANK = (g: Grade) => GRADES.indexOf(g);
/** Down the state from the north-west; the two valleys that have a study first. */
const BASINS: Record<string, string> = { Taquari: "Vale do Taquari", "Caí": "Vale do Caí", Uruguai: "Rio Uruguai", "Ibicuí": "Bacia do Ibicuí", "Quaraí": "Rio Quaraí", "Jacuí": "Rio Jacuí", Sinos: "Rio dos Sinos", "Gravataí": "Rio Gravataí", "Guaíba": "Guaíba" };
const ALONG = Object.keys(BASINS);

/** The list of a view: who has a warning first, then the others by river. Two of the views need the study of each level. */
function useSorted(order: Place[], past: State["past"], grades: Record<string, Grade>, view: View) {
  return useMemo(() => {
    const listed = view === "now" || view === "score" ? order : order.filter((p) => (view === "past" ? past.some((one) => one.slug === p.slug) : isStudied(p))), close = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0));
    const calling = view === "now" ? order.filter((p) => !["none", "blind"].includes(grades[p.slug])) : [];
    return { calling, quiet: listed.filter((p) => !calling.includes(p)).sort((a, b) => ALONG.indexOf(a.basin) - ALONG.indexOf(b.basin) || a.order - b.order), nearest: order.filter((p) => grades[p.slug] !== "blind").sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug]) || close(b) - close(a)).slice(0, 7) };
  }, [order, past, grades, view]);
}

/** The marks of the map. In the views about one place, `other` is the level it has there, not the one of now. */
function usePins(places: Place[], grades: Record<string, Grade>, now: number, slug: string | null, other: number | null) {
  return useMemo(() => places.map((p) => ({ place: p, grade: grades[p.slug], level: p.slug === slug ? (other === null ? "sem leitura" : metres(other)) : levelOf(p, now) })), [places, grades, now, slug, other]);
}

export function Dashboard({ first }: { first: State }) {
  const [state, setState] = useState(first), [now, setNow] = useState(first.read), [view, setView] = useState<View>("now"), [chosen, setChosen] = useState<string | null>(null), [lit, setLit] = useState<string | null>(null);
  const [tried, setTried] = useState<Record<string, number>>({}), [film, setFilm] = useState(1), [at, setAt] = useState(0), [playing, setPlaying] = useState(false);

  // The clock runs here, so that an old reading is seen growing old even when nothing new comes. It starts at once and so does the first
  // question: the page itself may have been kept for hours, and it must not pass for the river of now.
  useEffect(() => {
    const look = () => setNow(Date.now()), load = () => { fetch("/api/state").then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((s: State) => { setState((old) => (s.read >= old.read ? s : old)); look(); }).catch(look); };
    const tick = setInterval(look, 30_000), ask = setInterval(load, 300_000), start = setTimeout(() => { look(); load(); }, 0);
    return () => { clearInterval(tick); clearInterval(ask); clearTimeout(start); };
  }, []);

  const { places, gauges, past } = state, old = past[film], slug = view === "past" ? old.slug : view === "rise" && !STUDIED.has(chosen ?? "") ? "mucum" : chosen, place = places.find((p) => p.slug === slug) ?? null;
  const grades = useMemo(() => Object.fromEntries(places.map((p) => [p.slug, gradeOf(p, now)])) as Record<string, Grade>, [places, now]);
  const order = useMemo(() => [...places].sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug])), [places, grades]), worst = grades[order[0].slug];
  const level = place ? (tried[place.slug] ?? place.flood) : 0, last = place?.hours.at(-1)?.[1] ?? null, ahead = place ? mostOf(place) : null;
  const shown = !place ? null : view === "rise" ? level : view === "past" ? (lastSeen(old, Math.min(at, old.hours.length - 1))?.came ?? null) : Math.max(last ?? 0, ahead ?? 0);
  const move = useCallback((cm: number) => { if (slug) setTried((t) => ({ ...t, [slug]: cm })); }, [slug]);
  const pins = usePins(places, grades, now, view === "now" ? null : slug, shown);
  const { calling, quiet, nearest } = useSorted(order, past, grades, view);
  const told = shown === null ? "" : view === "rise" ? `Água com o rio em ${metres(shown)}` : view === "past" ? `Água com o rio em ${metres(shown)}, como naquela hora` : (ahead ?? 0) > (last ?? 0) ? `Previsão: a água se o rio chegar a ${metres(shown)}` : `Água agora, com o rio em ${metres(shown)}`;
  // In the views about one place a click on the empty map has nothing to clear.
  const choose = useCallback((next: string | null) => {
    if (view === "past") { const i = past.findIndex((p) => p.slug === next); if (i >= 0) { setFilm(i); setAt(0); setPlaying(false); } }
    else if (next || view === "now") setChosen(next);
  }, [view, past]);

  const open = (next: View) => {
    const film = past.findLastIndex((p) => p.slug === chosen);
    if (next === "past" && film >= 0) { setFilm(film); setAt(0); }
    setView(next); setPlaying(false);
  };

  useEffect(() => {
    if (!playing) return;
    const step = setInterval(() => setAt((i) => { if (i >= old.hours.length - 1) { setPlaying(false); return i; } return i + 1; }), 160);
    return () => clearInterval(step);
  }, [playing, old]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === "Escape" && view === "now") setChosen(null); };
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [view]);

  const made = Math.max(0, ...places.map((p) => p.forecast?.made ?? 0));
  const row = (p: Place) => {
    const cm = p.hours.at(-1)?.[1] ?? null, high = mostOf(p), way = (v: number) => `${Math.min(100, Math.max(1.5, share(p, v) * 100))}%`;
    return (
      <button key={p.slug} type="button" className={`row ${grades[p.slug]} ${slug === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`} aria-pressed={slug === p.slug} onClick={() => choose(chosen === p.slug && view === "now" ? null : p.slug)} onPointerEnter={() => setLit(p.slug)} onPointerLeave={() => setLit(null)}>
        <span className="name"><b>{p.name}</b>{grades[p.slug] === "none" ? <em>{levelOf(p, now)}</em> : <Badge grade={grades[p.slug]} />}</span>
        {grades[p.slug] !== "none" && <span className="nums"><em>{levelOf(p, now)}</em><small>{high === null ? "sem previsão" : `até ${metres(high)} em ${hoursOf(p)} h`}</small></span>}
        <span className="track"><i className="high" style={{ width: high === null ? 0 : way(high) }} /><i className="now" style={{ width: cm === null ? 0 : way(cm) }} /></span>
      </button>
    );
  };
  return (
    <main className={`board ${view}`}>
      <header className="top">
        <h1>Enchentes RS</h1>
        <nav aria-label="Telas">{(Object.keys(VIEWS) as View[]).map((v) => <button key={v} type="button" aria-current={view === v ? "page" : undefined} onClick={() => open(v)}>{VIEWS[v]}</button>)}</nav>
        <p className={`state ${worst}`}><i />{summary(places.map((p) => grades[p.slug]))}</p>
        <p className="made">Previsão {made ? ago(now - made) : "fora do ar"}</p>
        <p className="call">Não substitui a Defesa Civil: <b>199</b></p>
      </header>

      <section className="panel list" aria-label="Lugares">
        <Scroll>
          {calling.length > 0 && <div className="valley"><h2>Com aviso agora</h2>{calling.map(row)}</div>}
          {Object.entries(BASINS).map(([basin, title]) => { const some = quiet.filter((p) => p.basin === basin); return some.length > 0 && <div key={basin} className="valley"><h2>{title}</h2>{some.map(row)}</div>; })}
          <p className="hint">A barra vai do nível comum, vazia, ao nível de inundação, cheia.</p>
        </Scroll>
      </section>

      {view === "score" ? <Scores places={quiet} chosen={chosen} onChoose={(s) => { setChosen(s); setView("now"); }} /> : (
        <>
          <section className="panel ground-panel" aria-label="Mapa">
            <StateMap pins={pins} gauges={view === "now" ? gauges : NO_GAUGES} now={now} seen={view === "past" && old.flood === "2024-05"} chosen={slug} cm={shown} told={told} lit={lit} onChoose={choose} onLit={setLit} />
          </section>
          <section className="panel strip">
            {view === "now" && place && <><h3>{place.name}, últimos 3 dias e próximas {hoursOf(place)} horas</h3><Flow hours={place.hours} forecast={place.forecast} flood={place.flood} alert={place.alert} now={now} name={place.name} /></>}
            {view === "now" && !place && <><h3>Os sete mais perto de inundar: últimos 3 dias e a previsão, com o nível de inundação em vermelho</h3>{nearest.length === 0 && <p className="empty">Nenhuma régua com leitura recente e previsão em dia.</p>}<div className="smalls">{nearest.map((p) => <button key={p.slug} type="button" onClick={() => setChosen(p.slug)}><span>{p.name}</span><Small hours={p.hours} forecast={p.forecast} flood={p.flood} usual={p.usual} now={now} /></button>)}</div></>}
            {view === "rise" && place && <><h3>Casas alcançadas em {place.name} conforme o rio sobe</h3><Homes place={place} cm={level} onMove={move} /></>}
            {view === "past" && place && <><div className="films" role="group" aria-label="Enchentes">{past.map((p, i) => <button key={`${p.slug}${p.flood}`} type="button" aria-pressed={i === film} onClick={() => { setFilm(i); setAt(0); setPlaying(false); }}>{places.find((q) => q.slug === p.slug)!.name}<small>{month(p.flood)}</small></button>)}</div><PastChart past={old} place={place} at={Math.min(at, old.hours.length - 1)} onAt={(i) => { setPlaying(false); setAt(i); }} /><p className="lines"><i className="came" />medido na régua<i className="told" />provável, dito 12 horas antes<i className="fan" />até onde podia chegar</p></>}
          </section>
          <aside className="panel side">
            {view === "now" && (place ? <Now place={place} gauges={gauges} now={now} /> : <Overview places={places} gauges={gauges} now={now} onChoose={setChosen} />)}
            {view === "rise" && place && <Rise place={place} cm={level} onMove={move} onNow={() => move(Math.round((last ?? place.flood) / 10) * 10)} />}
            {view === "past" && place && <PastSide past={old} place={place} at={Math.min(at, old.hours.length - 1)} playing={playing} onPlay={() => { if (at >= old.hours.length - 1) setAt(0); setPlaying(!playing); }} />}
          </aside>
        </>
      )}
    </main>
  );
}
