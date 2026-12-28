"use client";

import { useState } from "react";
import { BASINS, find, nearTo, fits, type Filter } from "@/lib/filter";
import { ago, hourOf, metres } from "@/lib/format";
import { GRADES, levelOf, MEANS, NAMES, speaks, speedOfPlace, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Name } from "./Emblem";
import { Icon } from "./Icon";
import { Sign } from "./Mark";
import { Scroll } from "./ui";

export const VIEWS = { now: "Situação", rise: "Se o rio subir", past: "Enchentes passadas", score: "Acertos" };
export type View = keyof typeof VIEWS;

/** The runs come every three hours: after this, one was missed. */
const LATE = 5 * 3_600_000;
type Props = { view: View; /** The ones that have something to show in this view. */ places: Place[]; grades: Record<string, Grade>; filter: Filter; now: number; made: number; chosen: Place | null; lit: string | null; onOpen: (view: View) => void; onFilter: (filter: Filter) => void; onChoose: (slug: string) => void; onLit: (slug: string | null) => void };

/** The bar on the left: where to go, and what the whole panel is about. It never hides anything: a river opens to show its towns. */
export function Rail({ view, places, grades, filter, now, made, chosen, lit, onOpen, onFilter, onChoose, onLit }: Props) {
  const [text, setText] = useState(""), found = find(places, text).slice(0, 9), near = nearTo(places, text);
  const warned: Grade[] = Object.values(grades).filter((g) => g !== "none" && g !== "blind");
  // The river of the chosen town is open even when it is not a filter.
  const open = filter.basin ?? chosen?.basin ?? null, take = (slug: string) => { setText(""); onChoose(slug); };
  const row = (p: Place) => {
    const speed = speedOfPlace(p), grade = grades[p.slug];
    return (
      <button key={p.slug} type="button" className={`row ${grade} ${chosen?.slug === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`} aria-pressed={chosen?.slug === p.slug} onClick={() => take(p.slug)} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}>
        <Sign grade={grade} /><b>{p.name}</b><em className={speaks(p, now) ? "" : "late"}>{speaks(p, now) || !p.hours.length ? levelOf(p, now) : p.old ? metres(p.hours.at(-1)![1]) : ago(now - p.hours.at(-1)![0])}{speaks(p, now) && speed !== null && speed >= 1.5 && <Icon name="up" />}</em>
      </button>
    );
  };
  return (
    <aside className="rail">
      <p className="brand"><Name /><small>Monitoramento de cheias</small></p>
      <nav aria-label="Telas" style={{ "--at": (Object.keys(VIEWS) as View[]).indexOf(view) } as React.CSSProperties}>{(Object.keys(VIEWS) as View[]).map((v) => <button key={v} type="button" aria-current={view === v ? "page" : undefined} onClick={() => onOpen(v)}><Icon name={v} /><span>{VIEWS[v]}</span>{v === "now" && warned.length > 0 && <i className={GRADES.find((g) => warned.includes(g))}>{warned.length}</i>}</button>)}</nav>
      <section className="states" aria-label="Filtrar por situação">
        <h2>Situação<button type="button" className={filter.basin || filter.grade ? "" : "off"} disabled={!filter.basin && !filter.grade} onClick={() => onFilter({ basin: null, grade: null })}>Limpar filtro</button></h2>
        {GRADES.map((g) => { const n = places.filter((p) => fits(p, grades, { ...filter, grade: g })).length, on = filter.grade === g; return <button key={g} type="button" className={`pick ${g} ${on ? "on" : ""}`} aria-pressed={on} disabled={!n && !on} onClick={() => onFilter({ ...filter, grade: on ? null : g })}><Sign grade={g} /><span>{NAMES[g]}</span><em>{n}</em><small className="tip">{MEANS[g]}</small></button>; })}
      </section>
      <section className="list" aria-label="Rios e cidades">
        <label className="search"><Icon name="search" /><input type="text" value={text} placeholder="Buscar cidade" aria-label="Buscar cidade" autoComplete="off" spellCheck={false} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { const first = found[0] ?? near.find((n) => n.inside)?.some[0]; if (e.key === "Enter" && first) take(first.slug); if (e.key === "Escape") { e.stopPropagation(); setText(""); } }} />{text && <button type="button" aria-label="Apagar a busca" onClick={() => setText("")}><Icon name="close" /></button>}</label>
        <Scroll>
          {text.trim() ? <div className="towns">{found.map(row)}{near.map((n) => <div key={n.town} className="near"><p><b>{n.town}</b>{n.inside ? "A régua do município:" : "Sem previsão aqui. As réguas mais perto:"}</p>{n.some.map(row)}</div>)}{!found.length && !near.length && <p className="near"><b>Nada com esse nome</b>Nenhum município do estado se chama assim.</p>}</div> : <>
            <h2>Rio</h2>
            {Object.entries(BASINS).map(([basin, title]) => {
              const some = places.filter((p) => fits(p, grades, { basin, grade: filter.grade })), on = filter.basin === basin, worst = GRADES.find((g) => g !== "none" && g !== "blind" && some.some((p) => grades[p.slug] === g));
              return (
                <div key={basin} className={`river-of ${open === basin ? "open" : ""}`}>
                  <button type="button" className={`pick ${on ? "on" : ""} ${some.some((p) => p.slug === lit) ? "lit" : ""}`} aria-pressed={on} aria-expanded={open === basin} disabled={!some.length && !on} onClick={() => onFilter({ ...filter, basin: on ? null : basin })}><Icon name="open" /><span>{title}</span>{worst && <Sign grade={worst} />}<em>{some.length}</em></button>
                  {open === basin && <div className="towns">{some.sort((a, b) => a.order - b.order).map(row)}</div>}
                </div>
              );
            })}
          </>}
        </Scroll>
      </section>
      <footer><p className={made && now - made < LATE ? "" : "late"}><i />{made ? <>Previsão de <b>{hourOf(made)}</b><em>{ago(now - made)}</em></> : "Previsão fora do ar"}</p><div><b>199</b><p>Defesa Civil<small>Em perigo, ligue. Este painel não a substitui.</small></p></div></footer>
    </aside>
  );
}
