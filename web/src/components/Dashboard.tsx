"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { ago, metres, month } from "@/lib/format";
import { aidsOf, gradeOf, GRADES, levelOf, mostOf, share, summary, type Grade } from "@/lib/risk";
import type { State } from "@/lib/types";
import { Flow, Small } from "./Flow";
import { Homes } from "./Homes";
import { lastSeen, PastChart, PastSide } from "./PastFlood";
import { Scores } from "./Scores";
import { Badge, Now, Overview, Rise } from "./Side";
import { Scroll } from "./ui";

const ValleyMap = dynamic(() => import("./ValleyMap").then((m) => m.ValleyMap), { ssr: false, loading: () => <div className="map" /> });
const VIEWS = { now: "Situação", rise: "Se o rio subir", past: "Enchentes passadas", score: "Acertos" };
type View = keyof typeof VIEWS;
const RANK = (g: Grade) => GRADES.indexOf(g);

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

  const { places, past } = state, old = past[film], slug = view === "past" ? old.slug : view === "rise" ? (chosen ?? places[0].slug) : chosen, place = places.find((p) => p.slug === slug) ?? null;
  const grades = useMemo(() => Object.fromEntries(places.map((p) => [p.slug, gradeOf(p, now)])) as Record<string, Grade>, [places, now]);
  const order = useMemo(() => [...places].sort((a, b) => RANK(grades[a.slug]) - RANK(grades[b.slug])), [places, grades]), worst = grades[order[0].slug];
  const level = place ? (tried[place.slug] ?? place.flood) : 0, last = place?.hours.at(-1)?.[1] ?? null, ahead = place ? mostOf(place) : null;
  const shown = !place ? null : view === "rise" ? level : view === "past" ? (lastSeen(old, Math.min(at, old.hours.length - 1))?.came ?? null) : Math.max(last ?? 0, ahead ?? 0);
  const move = useCallback((cm: number) => { if (slug) setTried((t) => ({ ...t, [slug]: cm })); }, [slug]);
  const pins = useMemo(() => places.map((p) => ({ place: p, grade: grades[p.slug], level: view !== "now" && p.slug === slug ? (shown === null ? "sem leitura" : metres(shown)) : levelOf(p, now) })), [places, grades, view, slug, shown, now]);
  const aids = useMemo(() => aidsOf(places), [places]);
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
          {(["Taquari", "Caí"] as const).map((valley) => (
            <div key={valley} className="valley">
              <h2>Vale do {valley}</h2>
              {places.filter((p) => p.valley === valley).map((p) => {
                const cm = p.hours.at(-1)?.[1] ?? null, high = mostOf(p), way = (v: number) => `${Math.min(100, Math.max(1.5, share(p, v) * 100))}%`;
                return (
                  <button key={p.slug} type="button" className={`row ${grades[p.slug]} ${slug === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`} aria-pressed={slug === p.slug} onClick={() => choose(chosen === p.slug && view === "now" ? null : p.slug)} onPointerEnter={() => setLit(p.slug)} onPointerLeave={() => setLit(null)}>
                    <span className="name"><b>{p.name}</b><Badge grade={grades[p.slug]} /></span>
                    <span className="nums"><em>{levelOf(p, now)}</em><small>{high === null ? "sem previsão" : `até ${metres(high)} em 12 h`}</small></span>
                    <span className="track"><i className="high" style={{ width: high === null ? 0 : way(high) }} /><i className="now" style={{ width: cm === null ? 0 : way(cm) }} /></span>
                  </button>
                );
              })}
            </div>
          ))}
          <p className="hint">A barra vai do nível comum, vazia, ao nível de inundação, cheia.</p>
        </Scroll>
      </section>

      {view === "score" ? <Scores places={places} chosen={chosen} onChoose={(s) => { setChosen(s); setView("now"); }} /> : (
        <>
          <section className="panel ground-panel" aria-label="Mapa">
            <ValleyMap pins={pins} aids={aids} now={now} seen={view === "past" && old.flood === "2024-05"} chosen={slug} cm={shown} told={told} lit={lit} onChoose={choose} onLit={setLit} />
          </section>
          <section className="panel strip">
            {view === "now" && place && <><h3>{place.name}, últimos 3 dias e próximas 12 horas</h3><Flow hours={place.hours} forecast={place.forecast} flood={place.flood} alert={place.alert} now={now} name={place.name} /></>}
            {view === "now" && !place && <><h3>Do nível comum ao de inundação, em vermelho: últimos 3 dias e próximas 12 horas</h3><div className="smalls">{places.map((p) => <button key={p.slug} type="button" onClick={() => setChosen(p.slug)}><span>{p.name}</span><Small hours={p.hours} forecast={p.forecast} flood={p.flood} usual={p.usual} now={now} /></button>)}</div></>}
            {view === "rise" && place && <><h3>Casas alcançadas em {place.name} conforme o rio sobe</h3><Homes place={place} cm={level} onMove={move} /></>}
            {view === "past" && place && <><div className="films" role="group" aria-label="Enchentes">{past.map((p, i) => <button key={`${p.slug}${p.flood}`} type="button" aria-pressed={i === film} onClick={() => { setFilm(i); setAt(0); setPlaying(false); }}>{places.find((q) => q.slug === p.slug)!.name}<small>{month(p.flood)}</small></button>)}</div><PastChart past={old} place={place} at={Math.min(at, old.hours.length - 1)} onAt={(i) => { setPlaying(false); setAt(i); }} /><p className="lines"><i className="came" />medido na régua<i className="told" />provável, dito 12 horas antes<i className="fan" />até onde podia chegar</p></>}
          </section>
          <aside className="panel side">
            {view === "now" && (place ? <Now place={place} now={now} /> : <Overview places={places} now={now} onChoose={setChosen} />)}
            {view === "rise" && place && <Rise place={place} cm={level} onMove={move} onNow={() => move(Math.round((last ?? place.flood) / 10) * 10)} />}
            {view === "past" && place && <PastSide past={old} place={place} at={Math.min(at, old.hours.length - 1)} playing={playing} onPlay={() => { if (at >= old.hours.length - 1) setAt(0); setPlaying(!playing); }} />}
          </aside>
        </>
      )}
    </main>
  );
}
