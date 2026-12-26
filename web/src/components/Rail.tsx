"use client";

import { useEffect, useRef } from "react";
import { ago, metres } from "@/lib/format";
import { hoursOf, isFresh, levelOf, mostOf, speedOfPlace, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Icon, type IconName } from "./Icon";
import { Drop, partOf } from "./Mark";
import { Scroll } from "./ui";

export const VIEWS = { now: "Situação", rise: "Se o rio subir", past: "Enchentes passadas", score: "Acertos" };
export type View = keyof typeof VIEWS;
/** Down the state from the north-west; the two valleys that have a study first. */
export const BASINS: Record<string, string> = { Taquari: "Vale do Taquari", "Caí": "Vale do Caí", Uruguai: "Rio Uruguai", "Ibicuí": "Bacia do Ibicuí", "Quaraí": "Rio Quaraí", "Jacuí": "Rio Jacuí", Sinos: "Rio dos Sinos", "Gravataí": "Rio Gravataí", "Guaíba": "Guaíba" };

type Props = { view: View; calling: Place[]; quiet: Place[]; grades: Record<string, Grade>; now: number; made: number; chosen: string | null; lit: string | null; onOpen: (view: View) => void; onChoose: (slug: string) => void; onLit: (slug: string | null) => void };

const LISTS: Record<View, string> = { now: "", rise: "Escolha a cidade da simulação", past: "Escolha a cidade", score: "" };
/** The bar on the left: where to go, who has a warning, and all the places by river. */
export function Rail({ view, calling, quiet, grades, now, made, chosen, lit, onOpen, onChoose, onLit }: Props) {
  const list = useRef<HTMLElement>(null);
  // Chosen on the map, the place is brought into sight in the list too. Only the list moves: on a phone the page would jump.
  useEffect(() => {
    const box = list.current?.querySelector(".view"), one = box?.querySelector(".row.chosen");
    if (!box || !one || box.scrollHeight <= box.clientHeight + 2) return;
    const a = box.getBoundingClientRect(), b = one.getBoundingClientRect();
    if (b.top < a.top) box.scrollTop += b.top - a.top - 40; else if (b.bottom > a.bottom) box.scrollTop += b.bottom - a.bottom + 40;
  }, [chosen, view]);
  const row = (p: Place) => {
    const grade = grades[p.slug], most = mostOf(p), speed = speedOfPlace(p), hot = calling.includes(p);
    return (
      <button key={p.slug} type="button" className={`row ${grade} ${hot ? "hot" : ""} ${chosen === p.slug ? "chosen" : ""} ${lit === p.slug ? "lit" : ""}`} aria-pressed={chosen === p.slug} onClick={() => onChoose(p.slug)} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}>
        <Drop grade={grade} part={partOf(p, now)} />
        <span><b>{p.name}</b>{hot && <small>{most === null ? "sem previsão" : `até ${metres(most)} em ${hoursOf(p)} h`}</small>}</span>
        <em>{levelOf(p, now)}{isFresh(p, now) && speed !== null && Math.abs(speed) >= 1.5 && <i>{speed > 0 ? "↑" : "↓"}</i>}</em>
      </button>
    );
  };
  return (
    <aside className="rail">
      <div className="brand"><Drop grade="none" part={0.55} /><p><b>Enchentes RS</b><span>Rios do Rio Grande do Sul</span></p></div>
      <nav aria-label="Telas">{(Object.keys(VIEWS) as View[]).map((v) => <button key={v} type="button" aria-current={view === v ? "page" : undefined} onClick={() => onOpen(v)}><Icon name={v as IconName} />{VIEWS[v]}{v === "now" && calling.length > 0 && <i className={grades[calling[0].slug]}>{calling.length}</i>}</button>)}</nav>
      <section className="list" aria-label="Lugares" ref={list}>
        <Scroll>
          {LISTS[view] && <p className="ask">{LISTS[view]}</p>}
          {calling.length > 0 && <div className="valley"><h2>Com aviso agora</h2>{calling.map(row)}</div>}
          {Object.entries(BASINS).map(([basin, title]) => { const some = quiet.filter((p) => p.basin === basin); return some.length > 0 && <div key={basin} className="valley"><h2>{title}</h2>{some.map(row)}</div>; })}
        </Scroll>
      </section>
      <footer><p>Previsão {made ? ago(now - made) : "fora do ar"}</p><p>Não substitui a Defesa Civil: <b>199</b></p></footer>
    </aside>
  );
}
