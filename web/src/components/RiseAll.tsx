"use client";

import { useMemo } from "react";
import { BASINS, basinsOf } from "@/lib/filter";
import { alsoAt, cityOf, homesAt, homesIn, isStudied, levelAt, partOf, rough, stepAt } from "@/lib/risk";
import type { Say } from "@/lib/say";
import type { Place } from "@/lib/types";
import { Share } from "./Side";
import { Climbing } from "./Homes";
import { Icon } from "./Icon";
import { useSay } from "./Say";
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
const far = ({ t }: Say, part: number) => (part === 0 ? t("no nível de inundação", "at the flood level") : part === 100 ? t("na maior enchente de cada um", "at the greatest flood of each one") : t(`a ${part}% da maior enchente`, `${part}% of the way to the greatest flood`));

export function RiseAll({ places, part, where, onPart, onOpen, onLit }: { places: Place[]; part: number; where: string | null; onPart: (part: number) => void; onOpen: (slug: string) => void; onLit: (slug: string | null) => void }) {
  const s = useSay(), { t, count, upTo } = s, basins = basinsOf(s);
  const hits = useMemo(() => hitsAt(places, part), [places, part]), steps = useMemo(() => [0, 20, 40, 60, 80, 100].map((p) => ({ p, hits: hitsAt(places, p) })), [places]), whole = Math.max(1, sum(steps.at(-1)!.hits)), top = hits.filter((h) => h.homes > 0);
  const also = (key: "school" | "health" | "safety" | "public" | "firm") => { const n = hits.reduce((a, h) => a + (alsoAt(h.place, h.cm)?.[key] ?? 0), 0); return n ? upTo(count(key === "firm" ? rough(n) : n)) : t("nenhuma", "none"); };
  const part_ = [...top].map((h) => ({ ...h, part: Math.min(1, partOf(h.place, h.homes)) })).sort((a, b) => b.part - a.part).slice(0, 8), rivers = BASINS.map((basin) => ({ name: basins[basin], homes: hits.filter((h) => h.place.basin === basin).reduce((n, h) => n + h.homes, 0) })).filter((r) => r.homes).sort((a, b) => b.homes - a.homes);
  const town = (h: Hit) => ({ type: "button" as const, onClick: () => onOpen(h.place.slug), onPointerEnter: () => onLit(h.place.slug), onPointerLeave: () => onLit(null) }), rows = (n: number) => ({ "--rows": n }) as React.CSSProperties;
  return (
    <>
      <header className="who"><h2>{t("Todos os rios", "All rivers")}<small>{where ?? "Rio Grande do Sul"}</small></h2><p>{t("Cada rio vai do seu nível de inundação até a sua maior enchente. Escolha uma cidade para ver de perto.", "Each river goes from its flood level to its greatest flood. Choose a town to see it up close.")}</p></header>
      <Scroll>
        <div className="cards state all-of">
          <Card title={t("Casas alcançadas", "Homes reached")} note={far(s, part)}><dl><Fact label={t(`Em ${wet(hits)} de ${hits.length} municípios`, `In ${wet(hits)} of ${hits.length} municipalities`)} big>{sum(hits) ? upTo(count(sum(hits))) : t("nenhuma", "none")}</Fact><Share part={sum(hits)} whole={whole} told={t("do que a maior enchente de cada rio alcança", "of what the greatest flood of each river reaches")} />
            <div className="pair four"><Fact label={t("Escolas", "Schools")}>{also("school")}</Fact><Fact label={t("Saúde", "Health")}>{also("health")}</Fact><Fact label={t("Polícia, bombeiros", "Police, fire")}>{also("safety")}</Fact><Fact label={t("Empresas", "Businesses")}>{also("firm")}</Fact></div></dl></Card>
          <Card title={t("Conforme sobem juntos", "As they rise together")} note={t("clique num ponto", "click a step")}><div className="levels short all" style={rows(steps.length)}>{steps.map(({ p, hits: h }) => <button key={p} type="button" className={Math.abs(p - part) <= 10 && steps.reduce((a, one) => (Math.abs(one.p - part) < Math.abs(a - part) ? one.p : a), 0) === p ? "on" : ""} onClick={() => onPart(p)}><span>{p === 0 ? t("inundação", "flood level") : p === 100 ? t("a maior", "greatest") : `${p}%`}</span><div className="thread"><i style={{ width: `${(sum(h) / whole) * 100}%` }} /></div><em>{upTo(count(sum(h)))}</em></button>)}</div></Card>
          <Card title={t("Mais casas alcançadas", "Most homes reached")} note={t("até", "up to")}><div className="levels ranks" style={rows(8)}>{top.slice(0, 8).map((h) => <button key={h.place.slug} {...town(h)}><span>{h.place.name}</span><div className="thread"><i style={{ width: `${(h.homes / top[0].homes) * 100}%` }} /></div><em>{count(h.homes)}</em></button>)}</div></Card>
          <Card title={t("Maior parte da cidade", "Largest share of a town")} note={t("das casas do município", "of all its homes")}><div className="levels ranks" style={rows(8)}>{part_.map((h) => <button key={h.place.slug} {...town(h)}><span>{h.place.name}</span><div className="thread"><i style={{ width: `${h.part * 100}%` }} /></div><em>{h.part < 0.01 ? t("menos de 1", "less than 1") : Math.round(h.part * 100)}%</em></button>)}</div></Card>
          <Card title={t("Por rio", "By river")} note={t("até", "up to")}><div className="levels ranks" style={rows(9)}>{rivers.map((r) => <div key={r.name}><span>{r.name}</span><div className="thread"><i style={{ width: `${(r.homes / rivers[0].homes) * 100}%` }} /></div><em>{count(rough(r.homes))}</em></div>)}</div></Card>
          <Card title={t("Como ler", "How to read this")}><p className="hint">{t("É uma simulação, não uma previsão: os rios do estado não costumam chegar juntos à maior enchente. Serve para ver onde a água pega mais gente.", "This is a simulation, not a forecast: the rivers of the state do not usually reach their greatest floods together. It shows where the water catches the most people.")}</p><p className="hint">{t("As casas são endereços do Censo 2022. Em cidades com dique, a conta é a da água se ele falhasse.", "Homes are addresses of the 2022 Census. In towns with levees, the count is for the water if they failed.")}</p><dl className="foot"><div className="pair"><Fact label={t("Municípios", "Municipalities")}>{hits.length}</Fact><Fact label={t("Casas neles", "Homes in them")}>{count(rough(hits.reduce((n, h) => n + homesIn(h.place), 0)))}</Fact></div></dl></Card>
        </div>
      </Scroll>
    </>
  );
}

export function RiseAllChart({ places, part, onPart }: { places: Place[]; part: number; onPart: (part: number) => void }) {
  const { t } = useSay(), steps = useMemo(() => Array.from({ length: 101 }, (_, i) => { const h = hitsAt(places, i); return { level: i * 10, homeHigh: sum(h), home: h.reduce((n, one) => n + one.likely, 0) }; }), [places]);
  return <Climbing steps={steps} cm={part * 10} likely={false} marks={[]} title={t("Casas alcançadas com todos os rios subindo juntos", "Homes reached with all the rivers rising together")} said={(l) => (l === 0 ? t("inundação", "flood level") : l === 1000 ? t("maior enchente", "greatest flood") : `${l / 10}%`)} onMove={(l) => onPart(Math.round(l / 10))} />;
}

export function ClimbAll({ places, part, playing, onPlay }: { places: Place[]; part: number; playing: boolean; onPlay: () => void }) {
  const s = useSay(), { t, count, upTo } = s, hits = hitsAt(places, part);
  return <div className="climb"><header><p><strong>{t("Todos os rios", "All rivers")}</strong> {far(s, part)}</p><b>{sum(hits) ? `${upTo(count(sum(hits)))} ${t("casas", "homes")}` : t("nenhuma casa", "no homes")}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? t("Pausar", "Pause") : t("Simular a subida", "Simulate the rise")}</button></header></div>;
}
