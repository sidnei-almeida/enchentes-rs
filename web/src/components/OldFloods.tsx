"use client";

import { useMemo } from "react";
import { count, dayOf, metres } from "@/lib/format";
import type { Flood, Place } from "@/lib/types";
import { Card, Scroll } from "./ui";

const HOUR = 3_600_000, LONG = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "UTC" }), SHORT = new Intl.DateTimeFormat("pt-BR", { month: "short", year: "numeric", timeZone: "UTC" });
export type Old = { place: Place; flood: Flood };
/** The month of the top, as a number that goes on from one year to the next. */
export const monthAt = (at: number) => { const d = new Date(at - 3 * HOUR); return d.getUTCFullYear() * 12 + d.getUTCMonth(); };
const dayIn = (month: number) => Date.UTC(Math.floor(month / 12), month % 12, 15);
export const monthName = (month: number) => { const text = LONG.format(dayIn(month)); return text[0].toUpperCase() + text.slice(1); };
export const shortName = (at: number) => SHORT.format(dayIn(monthAt(at))).replace(".", "").replace(" de ", " ");
/** Every flood of these places, the last one first. */
export const oldOf = (places: Place[]): Old[] => places.flatMap((place) => place.floods.map((flood) => ({ place, flood }))).sort((a, b) => b.flood.top - a.flood.top);
export const overBy = ({ place, flood }: Old) => flood.peak - place.flood;
const floods = (n: number) => `${count(n)} ${n === 1 ? "enchente" : "enchentes"}`, towns = (n: number) => `${n} ${n === 1 ? "cidade" : "cidades"}`;
/** Towns that read the same gauge had the same flood: told once, with both names. */
const joined = (all: Old[]) => all.filter((o, i) => all.findIndex((q) => q.place.gauge === o.place.gauge && q.flood.start === o.flood.start) === i).map((o) => ({ ...o, name: all.filter((q) => q.place.gauge === o.place.gauge && q.flood.start === o.flood.start).map((q) => q.place.name).join(" e ") }));

type Ways = { onOpen: (o: Old) => void; onLit: (slug: string | null) => void };
const Rows = ({ rows, most, day, wet, onOpen, onLit }: { rows: (Old & { name: string })[]; most: number; /** Inside a month the day is enough. */ day?: boolean; /** The towns that are flooded at this hour. */ wet: Set<string> } & Ways) => (
  <div className="levels olds" style={{ "--rows": rows.length } as React.CSSProperties}>
    {rows.map((o) => <button key={`${o.place.slug}${o.flood.start}`} type="button" onClick={() => onOpen(o)} onPointerEnter={() => onLit(o.place.slug)} onPointerLeave={() => onLit(null)}><span>{o.name}</span><time>{wet.has(o.place.slug) && o.flood === o.place.floods.at(-1) ? <b>agora</b> : day ? (o.flood.timed ? dayOf(o.flood.top) : "") : shortName(o.flood.top)}</time><div className="thread"><i style={{ width: `${Math.max(1, (overBy(o) / most) * 100)}%` }} /></div><em>{metres(overBy(o))}</em></button>)}
  </div>
);

/** All the floods on record in the state, and the way into each one: the greatest, the last ones, by town or by month. */
export function OldFloods({ places, month, where, wet, onMonth, onOpen, onLit }: { places: Place[]; month: number | null; where: string | null; wet: Set<string>; onMonth: (month: number | null) => void } & Ways) {
  const all = oldOf(places), ways = { wet, onOpen, onLit }, high = [...all].sort((a, b) => overBy(b) - overBy(a)), most = Math.max(1, ...all.map(overBy));
  const mine = month === null ? [] : high.filter((o) => monthAt(o.flood.top) === month).map((o) => ({ ...o, name: o.place.name })), crowd = mine.length > 20, first = month === null ? joined(high).slice(0, 13) : mine, last = joined(all).slice(0, month === null ? 13 : Math.max(4, 26 - mine.length));
  const by = [...places].sort((a, b) => b.floods.length - a.floods.length || a.name.localeCompare(b.name)).filter((p) => p.floods.length), often = Math.max(1, ...by.map((p) => p.floods.length));
  return (
    <>
      <header className="who"><h2>{month === null ? "Todas as enchentes" : monthName(month)}<small>{where ?? "Rio Grande do Sul"}</small></h2><div className="acts">{month !== null && <button type="button" className="quiet" onClick={() => onMonth(null)}>Todos os meses</button>}</div>
        <p>{month === null ? `${floods(all.length)} em ${towns(by.length)}${all.length ? ` desde ${new Date(all.at(-1)!.flood.top).getFullYear()}` : ""}. Escolha uma para ver no mapa.` : `${floods(mine.length)} em ${towns(new Set(mine.map((o) => o.place.slug)).size)}. Escolha uma para ver a água chegar.`}</p></header>
      <Scroll>
        <div className={`cards olds-of ${crowd ? "crowd" : ""}`} style={{ "--a": first.length, "--b": last.length } as React.CSSProperties}>
          <Card title={month === null ? "Maiores do registro" : `Em ${monthName(month).toLowerCase()}`} note="acima da inundação"><Rows rows={first} most={most} day={month !== null} {...ways} /></Card>
          {!crowd && <Card title="Mais recentes" note="acima da inundação"><Rows rows={last} most={most} {...ways} /></Card>}
          {!crowd && <Card title="Por cidade" note="enchentes e a maior" className="tall">
            <div className="levels olds towns-of" style={{ "--rows": by.length } as React.CSSProperties}>{by.map((p) => { const top = p.floods.reduce((a, f) => (f.peak > a.peak ? f : a)); return <button key={p.slug} type="button" onClick={() => onOpen({ place: p, flood: top })} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}><span>{p.name}</span><div className="thread"><i style={{ width: `${(p.floods.length / often) * 100}%` }} /></div><em>{p.floods.length}</em><em>{metres(top.peak)}</em></button>; })}</div>
          </Card>}
        </div>
      </Scroll>
    </>
  );
}

/** The record as a line of time: a stem for each month, as high as the number of towns that it flooded. */
export function Months({ places, month, onMonth }: { places: Place[]; month: number | null; onMonth: (month: number | null) => void }) {
  const each = useMemo(() => { const n = new Map<number, number>(); for (const o of oldOf(places)) n.set(monthAt(o.flood.top), (n.get(monthAt(o.flood.top)) ?? 0) + 1); return n; }, [places]);
  const from = Math.floor(Math.min(...each.keys()) / 12) * 12, to = Math.max(...each.keys()), most = Math.max(...each.values(), 1), line = Array.from({ length: each.size ? to - from + 1 : 0 }, (_, i) => from + i);
  return (
    <div className="ages months" role="group" aria-label="Enchentes por mês">
      {line.map((m, i) => { const n = each.get(m) ?? 0; return (
        <button key={m} type="button" disabled={!n} aria-pressed={m === month} aria-label={`${monthName(m)}: ${floods(n)}`} onClick={() => onMonth(m === month ? null : m)}>
          {n > 0 && <i style={{ height: `${(n / most) * 100}%` }} />}<small>{m % 12 === 0 ? m / 12 : ""}</small>
          {n > 0 && <span className={`tip ${i > line.length * 0.8 ? "back" : ""}`}>{monthName(m)}<b>{floods(n)}</b></span>}
        </button>
      ); })}
    </div>
  );
}
