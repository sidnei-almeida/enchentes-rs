"use client";

import { useState } from "react";
import { BASINS, basinsOf, find, nearTo, fits, type Filter } from "@/lib/filter";
import { GRADES, levelOf, namesOf, sensesOf, speaks, speedOfPlace, type Grade } from "@/lib/risk";
import { each } from "@/lib/say";
import type { Place } from "@/lib/types";
import { Name } from "./Emblem";
import { Icon } from "./Icon";
import { Sign } from "./Mark";
import { Languages, useSay } from "./Say";
import { Scroll } from "./ui";

const VIEWS = ["now", "rise", "past", "score"] as const;
export type View = (typeof VIEWS)[number];
const viewsOf = each(({ t }): Record<View, string> => ({ now: t("Situação", "Now"), rise: t("Se o rio subir", "If the river rises"), past: t("Enchentes passadas", "Past floods"), score: t("Acertos", "Track record") }));

/** The runs come every three hours: after this, one was missed. */
const LATE = 5 * 3_600_000;
type Props = { view: View; /** The ones that have something to show in this view. */ places: Place[]; grades: Record<string, Grade>; filter: Filter; now: number; made: number; chosen: Place | null; lit: string | null; onOpen: (view: View) => void; onFilter: (filter: Filter) => void; onChoose: (slug: string) => void; onLit: (slug: string | null) => void };

/** The bar on the left: where to go, and what the whole panel is about. It never hides anything: a river opens to show its towns. */
export function Rail({ view, places, grades, filter, now, made, chosen, lit, onOpen, onFilter, onChoose, onLit }: Props) {
  const s = useSay(), { t, metres, hourOf, ago } = s, names = namesOf(s), senses = sensesOf(s), views = viewsOf(s), basins = basinsOf(s);
  const [text, setText] = useState(""), found = find(places, text).slice(0, 9), near = nearTo(places, text);
  const warned: Grade[] = Object.values(grades).filter((g) => g !== "none" && g !== "blind");
  // The river of the chosen town is open even when it is not a filter.
  const open = filter.basin ?? chosen?.basin ?? null, take = (slug: string) => { setText(""); onChoose(slug); };
  const row = (p: Place) => {
    const speed = speedOfPlace(p), grade = grades[p.slug];
    return (
      <button key={p.slug} type="button" className={`row ${grade} ${chosen?.slug === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`} aria-pressed={chosen?.slug === p.slug} onClick={() => take(p.slug)} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}>
        <Sign grade={grade} /><b>{p.name}</b><em className={speaks(p, now) ? "" : "late"}>{speaks(p, now) || !p.hours.length ? levelOf(s, p, now) : p.old ? metres(p.hours.at(-1)![1]) : ago(now - p.hours.at(-1)![0])}{speaks(p, now) && speed !== null && speed >= 1.5 && <Icon name="up" />}</em>
      </button>
    );
  };
  return (
    <aside className="rail">
      <div className="brand"><Name /><p><small>{t("Monitoramento de cheias", "Flood monitoring")}</small><Languages /></p></div>
      <nav aria-label={t("Telas", "Screens")} style={{ "--at": VIEWS.indexOf(view) } as React.CSSProperties}>{VIEWS.map((v) => <button key={v} type="button" aria-current={view === v ? "page" : undefined} onClick={() => onOpen(v)}><Icon name={v} /><span>{views[v]}</span>{v === "now" && warned.length > 0 && <i className={GRADES.find((g) => warned.includes(g))}>{warned.length}</i>}</button>)}</nav>
      <section className="states" aria-label={t("Filtrar por situação", "Filter by status")}>
        <h2>{t("Situação", "Status")}<button type="button" className={filter.basin || filter.grade ? "" : "off"} disabled={!filter.basin && !filter.grade} onClick={() => onFilter({ basin: null, grade: null })}>{t("Limpar filtro", "Clear filter")}</button></h2>
        {GRADES.map((g) => { const n = places.filter((p) => fits(p, grades, { ...filter, grade: g })).length, on = filter.grade === g; return <button key={g} type="button" className={`pick ${g} ${on ? "on" : ""}`} aria-pressed={on} disabled={!n && !on} onClick={() => onFilter({ ...filter, grade: on ? null : g })}><Sign grade={g} /><span>{names[g]}</span><em>{n}</em><small className="tip">{senses[g]}</small></button>; })}
      </section>
      <section className="list" aria-label={t("Rios e cidades", "Rivers and towns")}>
        <label className="search"><Icon name="search" /><input type="text" value={text} placeholder={t("Buscar cidade", "Find a town")} aria-label={t("Buscar cidade", "Find a town")} autoComplete="off" spellCheck={false} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { const first = found[0] ?? near.find((n) => n.inside)?.some[0]; if (e.key === "Enter" && first) take(first.slug); if (e.key === "Escape") { e.stopPropagation(); setText(""); } }} />{text && <button type="button" aria-label={t("Apagar a busca", "Clear the search")} onClick={() => setText("")}><Icon name="close" /></button>}</label>
        <Scroll>
          {text.trim() ? <div className="towns">{found.map(row)}{near.map((n) => <div key={n.town} className="near"><p><b>{n.town}</b>{n.inside ? t("A régua do município:", "The gauge in this municipality:") : t("Sem previsão aqui. As réguas mais perto:", "No forecast here. The nearest gauges:")}</p>{n.some.map(row)}</div>)}{!found.length && !near.length && <p className="near"><b>{t("Nada com esse nome", "Nothing by that name")}</b>{t("Nenhum município do estado se chama assim.", "No municipality in the state is called that.")}</p>}</div> : <>
            <h2>{t("Rio", "River")}</h2>
            {BASINS.map((basin) => {
              const some = places.filter((p) => fits(p, grades, { basin, grade: filter.grade })), on = filter.basin === basin, worst = GRADES.find((g) => g !== "none" && g !== "blind" && some.some((p) => grades[p.slug] === g));
              return (
                <div key={basin} className={`river-of ${open === basin ? "open" : ""}`}>
                  <button type="button" className={`pick ${on ? "on" : ""} ${some.some((p) => p.slug === lit) ? "lit" : ""}`} aria-pressed={on} aria-expanded={open === basin} disabled={!some.length && !on} onClick={() => onFilter({ ...filter, basin: on ? null : basin })}><Icon name="open" /><span>{basins[basin]}</span>{worst && <Sign grade={worst} />}<em>{some.length}</em></button>
                  {open === basin && <div className="towns">{some.sort((a, b) => a.order - b.order).map(row)}</div>}
                </div>
              );
            })}
          </>}
        </Scroll>
      </section>
      <footer><p className={made && now - made < LATE ? "" : "late"}><i />{made ? <>{t("Previsão de", "Forecast from")} <b>{hourOf(made)}</b><em>{ago(now - made)}</em></> : t("Previsão fora do ar", "Forecast unavailable")}</p><div><b>199</b><p>{t("Defesa Civil", "Civil Defence")}<small>{t("Em perigo, ligue. Este painel não a substitui.", "In danger, call. This site does not replace it.")}</small></p></div></footer>
    </aside>
  );
}
