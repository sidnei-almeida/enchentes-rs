"use client";

import { useEffect, useMemo, useState } from "react";
import { count, metres } from "@/lib/format";
import { KINDS, SIGNS } from "@/lib/icons";
import { alsoAt, drawnOf } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Fact, useSize } from "./ui";

type Spot = { name: string; kind: string; level: number };
const kept = new Map<string, Promise<Spot[]>>(), NONE: Spot[] = [], TRADE = ["market", "pharmacy", "fuel", "firm"], ORDER = Object.keys(KINDS);
/** What stands in the municipality and the water can get to: the signs of the map, as a list. */
const spotsOf = (from: string) => kept.get(from) ?? kept.set(from, fetch(`/map/${from}/services.json`).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((all: GeoJSON.FeatureCollection) => all.features.flatMap(({ properties: p }) => (p && p.l > 0 && p.o !== 0 ? [{ name: p.n, kind: p.k, level: p.l }] : []))).catch(() => { kept.delete(from); return NONE; })).get(from)!;

/** How many of each kind a level reaches, under the homes. */
export function Others({ place, cm }: { place: Place; cm: number | null }) {
  const also = alsoAt(place, cm), said = (n: number | undefined, none: string) => (n ? `até ${count(n)}` : none);
  return (
    <div className="pair four">
      <Fact label="Escolas">{said(also?.school, "nenhuma")}</Fact><Fact label="Saúde">{said(also?.health, "nenhuma")}</Fact>
      <Fact label="Polícia, bombeiros">{said(also?.safety, "nenhum")}</Fact><Fact label="Empresas">{said(also?.firm, "nenhuma")}</Fact>
    </div>
  );
}

/** The places that matter by name: the last ones that the water got to, and under them the next ones. */
export function Spots({ place, cm }: { place: Place; cm: number }) {
  const from = drawnOf(place)?.from ?? null, [all, setAll] = useState<{ from: string | null; spots: Spot[] }>({ from: null, spots: NONE }), [box, { height, unit }] = useSize<HTMLDivElement>();
  useEffect(() => {
    if (!from) return;
    let live = true; spotsOf(from).then((spots) => { if (live) setAll({ from, spots }); });
    return () => { live = false; };
  }, [from]);
  const spots = useMemo(() => all.spots.filter((s) => !TRADE.includes(s.kind)).sort((a, b) => a.level - b.level || ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind)), [all]);
  const room = Math.max(3, Math.floor(height / (24.5 * unit))), wet = spots.filter((s) => s.level <= cm), dry = spots.filter((s) => s.level > cm), ahead = Math.min(dry.length, Math.max(room - wet.length, Math.floor(room * 0.4))), shown = [...wet.slice(-Math.max(0, room - ahead)), ...dry.slice(0, ahead)];
  return (
    <div className="spots-of" ref={box}>
      {all.from === from && !spots.length && <p className="hint">Nenhuma escola, unidade de saúde ou serviço público daqui aparece na água desenhada.</p>}
      {all.from === from && shown.map((s, i) => <div key={`${s.name}${s.kind}${s.level}${i}`} className={s.level <= cm ? "wet" : ""}><svg viewBox="0 0 24 24" aria-label={KINDS[s.kind]}><path d={SIGNS[s.kind]} /></svg><span>{s.name}</span><em>{metres(s.level, false)}</em></div>)}
    </div>
  );
}
