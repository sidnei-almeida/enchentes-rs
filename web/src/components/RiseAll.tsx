"use client";

import { useMemo } from "react";
import { count } from "@/lib/format";
import { BASINS } from "@/lib/filter";
import { alsoAt, cityOf, homesAt, homesIn, isStudied, levelAt, partOf, rough, stepAt } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Share } from "./Side";
import { Climbing } from "./Homes";
import { Icon } from "./Icon";
import { Card, Fact, Scroll } from "./ui";

export type Hit = { place: Place; cm: number; homes: number; likely: number };
/** What the water reaches in each municipality with every river at the same part of its way, from its flood level to its highest flood. */
export function hitsAt(places: Place[], part: number): Hit[] {
  const best = new Map<string, Hit>();
  for (const place of places) {
    if (!isStudied(place)) continue;
    const cm = levelAt(place, part / 100), one = { place, cm, homes: homesAt(place, cm), likely: stepAt(place, cm)?.home ?? 0 }, city = cityOf(place.slug), old = best.get(city);
    // Two places in one municipality see the same homes: the worst one counts.
    if (!old || one.homes > old.homes) best.set(city, one);
  }
  return [...best.values()].sort((a, b) => b.homes - a.homes);
}
const sum = (all: Hit[]) => rough(all.reduce((n, h) => n + h.homes, 0)), wet = (all: Hit[]) => all.filter((h) => h.homes > 0).length;
const far = (part: number) => (part === 0 ? "no nível de inundação" : part === 100 ? "na maior enchente de cada um" : `a ${part}% da maior enchente`);

export function RiseAll({ places, part, where, onPart, onOpen, onLit }: { places: Place[]; part: number; where: string | null; onPart: (part: number) => void; onOpen: (slug: string) => void; onLit: (slug: string | null) => void }) {
  const hits = useMemo(() => hitsAt(places, part), [places, part]), steps = useMemo(() => [0, 20, 40, 60, 80, 100].map((p) => ({ p, hits: hitsAt(places, p) })), [places]), whole = Math.max(1, sum(steps.at(-1)!.hits)), top = hits.filter((h) => h.homes > 0);
  const also = (key: "school" | "health" | "safety" | "public" | "firm") => { const n = hits.reduce((a, h) => a + (alsoAt(h.place, h.cm)?.[key] ?? 0), 0); return n ? `até ${count(key === "firm" ? rough(n) : n)}` : "nenhuma"; };
  const part_ = [...top].map((h) => ({ ...h, part: Math.min(1, partOf(h.place, h.homes)) })).sort((a, b) => b.part - a.part).slice(0, 8), rivers = Object.entries(BASINS).map(([basin, name]) => ({ name, homes: hits.filter((h) => h.place.basin === basin).reduce((n, h) => n + h.homes, 0) })).filter((r) => r.homes).sort((a, b) => b.homes - a.homes);
  const town = (h: Hit) => ({ type: "button" as const, onClick: () => onOpen(h.place.slug), onPointerEnter: () => onLit(h.place.slug), onPointerLeave: () => onLit(null) }), rows = (n: number) => ({ "--rows": n }) as React.CSSProperties;
  return (
    <>
      <header className="who"><h2>Todos os rios<small>{where ?? "Rio Grande do Sul"}</small></h2><p>Cada rio vai do seu nível de inundação até a sua maior enchente. Escolha uma cidade para ver de perto.</p></header>
      <Scroll>
        <div className="cards state all-of">
          <Card title="Casas alcançadas" note={far(part)}><dl><Fact label={`Em ${wet(hits)} de ${hits.length} municípios`} big>{sum(hits) ? `até ${count(sum(hits))}` : "nenhuma"}</Fact><Share part={sum(hits)} whole={whole} told="do que a maior enchente de cada rio alcança" />
            <div className="pair four"><Fact label="Escolas">{also("school")}</Fact><Fact label="Saúde">{also("health")}</Fact><Fact label="Polícia, bombeiros">{also("safety")}</Fact><Fact label="Empresas">{also("firm")}</Fact></div></dl></Card>
          <Card title="Conforme sobem juntos" note="clique num ponto"><div className="levels short all" style={rows(steps.length)}>{steps.map(({ p, hits: h }) => <button key={p} type="button" className={Math.abs(p - part) <= 10 && steps.reduce((a, s) => (Math.abs(s.p - part) < Math.abs(a - part) ? s.p : a), 0) === p ? "on" : ""} onClick={() => onPart(p)}><span>{p === 0 ? "inundação" : p === 100 ? "a maior" : `${p}%`}</span><div className="thread"><i style={{ width: `${(sum(h) / whole) * 100}%` }} /></div><em>até {count(sum(h))}</em></button>)}</div></Card>
          <Card title="Mais casas alcançadas" note="até"><div className="levels ranks" style={rows(8)}>{top.slice(0, 8).map((h) => <button key={h.place.slug} {...town(h)}><span>{h.place.name}</span><div className="thread"><i style={{ width: `${(h.homes / top[0].homes) * 100}%` }} /></div><em>{count(h.homes)}</em></button>)}</div></Card>
          <Card title="Maior parte da cidade" note="das casas do município"><div className="levels ranks" style={rows(8)}>{part_.map((h) => <button key={h.place.slug} {...town(h)}><span>{h.place.name}</span><div className="thread"><i style={{ width: `${h.part * 100}%` }} /></div><em>{h.part < 0.01 ? "menos de 1" : Math.round(h.part * 100)}%</em></button>)}</div></Card>
          <Card title="Por rio" note="até"><div className="levels ranks" style={rows(9)}>{rivers.map((r) => <div key={r.name}><span>{r.name}</span><div className="thread"><i style={{ width: `${(r.homes / rivers[0].homes) * 100}%` }} /></div><em>{count(rough(r.homes))}</em></div>)}</div></Card>
          <Card title="Como ler"><p className="hint">É uma simulação, não uma previsão: os rios do estado não costumam chegar juntos à maior enchente. Serve para ver onde a água pega mais gente.</p><p className="hint">As casas são endereços do Censo 2022. Em cidades com dique, a conta é a da água se ele falhasse.</p><dl className="foot"><div className="pair"><Fact label="Municípios">{hits.length}</Fact><Fact label="Casas neles">{count(rough(hits.reduce((n, h) => n + homesIn(h.place), 0)))}</Fact></div></dl></Card>
        </div>
      </Scroll>
    </>
  );
}

export function RiseAllChart({ places, part, onPart }: { places: Place[]; part: number; onPart: (part: number) => void }) {
  const steps = useMemo(() => Array.from({ length: 101 }, (_, i) => { const h = hitsAt(places, i); return { level: i * 10, homeHigh: sum(h), home: h.reduce((n, one) => n + one.likely, 0) }; }), [places]);
  return <Climbing steps={steps} cm={part * 10} likely={false} marks={[]} title="Casas alcançadas com todos os rios subindo juntos" said={(l) => (l === 0 ? "inundação" : l === 1000 ? "maior enchente" : `${l / 10}%`)} onMove={(l) => onPart(Math.round(l / 10))} />;
}

export function ClimbAll({ places, part, playing, onPlay }: { places: Place[]; part: number; playing: boolean; onPlay: () => void }) {
  const hits = hitsAt(places, part);
  return <div className="climb"><header><p><strong>Todos os rios</strong> {far(part)}</p><b>{sum(hits) ? `até ${count(sum(hits))} casas` : "nenhuma casa"}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : part >= 100 ? "Ver de novo" : "Simular a subida"}</button></header></div>;
}
