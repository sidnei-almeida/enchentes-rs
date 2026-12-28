"use client";

import { useEffect, useRef, useState } from "react";
import { BASINS, basinsOf } from "@/lib/filter";
import { levelOf, speaks, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Icon } from "./Icon";
import { Sign } from "./Mark";
import { useSay } from "./Say";

/** The towns that a view can show, down the rivers, and the ones that the arrows go through. */
export type Towns = { all: Place[]; near: Place[]; grades: Record<string, Grade>; now: number; onChoose: (slug: string) => void; onLit: (slug: string | null) => void };

/** What the arrows go through when it is not the towns: the floods of one of them. */
export type Turn = { back: (() => void) | null; next: (() => void) | null };
/** Who is on screen, over the cards, and the way to another town: the name opens all of them, the arrows go down the river. */
export function Who({ place, line, towns, turn, onClose, children }: { place: Place; line: React.ReactNode; towns: Towns; turn?: Turn; /** Leaves the town: the map goes back to the whole state. */ onClose: () => void; children?: React.ReactNode }) {
  const s = useSay(), { t, ago, metres } = s, basins = basinsOf(s);
  const [open, setOpen] = useState(false), box = useRef<HTMLElement>(null), { all, near, grades, now, onChoose, onLit } = towns;
  useEffect(() => {
    if (!open) return;
    const out = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); setOpen(false); } };
    document.addEventListener("pointerdown", out); document.addEventListener("keydown", key, true);
    return () => { document.removeEventListener("pointerdown", out); document.removeEventListener("keydown", key, true); };
  }, [open]);
  const ring = near.some((p) => p.slug === place.slug) && near.length > 1 ? near : all, at = ring.findIndex((p) => p.slug === place.slug), next = (by: number) => ring[(at + by + ring.length) % ring.length];
  const take = (p: Place) => { setOpen(false); onLit(null); if (p.slug !== place.slug) onChoose(p.slug); };
  return (
    <header className="who" ref={box}>
      <h2><button type="button" className="other" aria-expanded={open} aria-haspopup="true" onClick={() => setOpen(!open)}>{place.name}<Icon name="falling" /></button><small>{s.riverOf(place.river)}</small></h2>
      <div className="acts">{children}
      <div className="turn"><button type="button" aria-label={turn ? t("Enchente anterior", "Previous flood") : `${t("Cidade anterior", "Previous town")}: ${next(-1).name}`} disabled={turn && !turn.back} onClick={turn ? () => turn.back?.() : () => take(next(-1))}><Icon name="back" /></button><button type="button" aria-label={turn ? t("Enchente seguinte", "Next flood") : `${t("Próxima cidade", "Next town")}: ${next(1).name}`} disabled={turn && !turn.next} onClick={turn ? () => turn.next?.() : () => take(next(1))}><Icon name="open" /></button><button type="button" className="shut" aria-label={t("Fechar e ver o estado todo", "Close and see the whole state")} onClick={onClose}><Icon name="close" /></button></div></div>
      <p>{line}</p>
      {open && (
        <div className="all-towns">
          {BASINS.map((basin) => { const some = all.filter((p) => p.basin === basin); return some.length > 0 && (
            <section key={basin}><h4>{basins[basin]}</h4>
              {some.map((p) => <button key={p.slug} type="button" className={`row ${grades[p.slug]} ${p.slug === place.slug ? "chosen" : ""}`} onClick={() => take(p)} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}><Sign grade={grades[p.slug]} /><b>{p.name}</b><em className={speaks(p, now) ? "" : "late"}>{speaks(p, now) || !p.hours.length ? levelOf(s, p, now) : p.old ? metres(p.hours.at(-1)![1]) : ago(now - p.hours.at(-1)![0])}</em></button>)}
            </section>
          ); })}
        </div>
      )}
    </header>
  );
}
