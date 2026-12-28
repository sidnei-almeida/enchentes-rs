"use client";

import { useEffect, useMemo, useState } from "react";
import { calledIn, KINDS, kindsOf, SIGNS } from "@/lib/icons";
import { alsoAt, drawnOf } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { useSay } from "./Say";
import { Fact, useSize } from "./ui";

type Spot = { name: string; kind: string; level: number };
const kept = new Map<string, Promise<Spot[]>>(), NONE: Spot[] = [], TRADE = ["market", "pharmacy", "fuel", "firm"], ORDER = KINDS;
/** What stands in the municipality and the water can get to: the signs of the map, as a list. */
const spotsOf = (from: string) => kept.get(from) ?? kept.set(from, fetch(`/map/${from}/services.json`).then((r) => (r.ok ? r.json() : Promise.reject(r.status))).then((all: GeoJSON.FeatureCollection) => all.features.flatMap(({ properties: p }) => (p && p.l > 0 && p.o !== 0 ? [{ name: p.n, kind: p.k, level: p.l }] : []))).catch(() => { kept.delete(from); return NONE; })).get(from)!;

/** How many of each kind a level reaches, under the homes. */
export function Others({ place, cm }: { place: Place; cm: number | null }) {
  const { t, count, upTo } = useSay(), also = alsoAt(place, cm), said = (n: number | undefined, none: string) => (n ? upTo(count(n)) : none), none = t("nenhuma", "none");
  return (
    <div className="pair four">
      <Fact label={t("Escolas", "Schools")}>{said(also?.school, none)}</Fact><Fact label={t("Saúde", "Health")}>{said(also?.health, none)}</Fact>
      <Fact label={t("Polícia, bombeiros", "Police, fire")}>{said(also?.safety, t("nenhum", "none"))}</Fact><Fact label={t("Empresas", "Businesses")}>{said(also?.firm, none)}</Fact>
    </div>
  );
}

/** The places that matter by name: the last ones that the water got to, and under them the next ones. */
export function Spots({ place, cm }: { place: Place; cm: number }) {
  const s = useSay(), kinds = kindsOf(s), from = drawnOf(place)?.from ?? null, [all, setAll] = useState<{ from: string | null; spots: Spot[] }>({ from: null, spots: NONE }), [box, { height, unit }] = useSize<HTMLDivElement>();
  useEffect(() => {
    if (!from) return;
    let live = true; spotsOf(from).then((spots) => { if (live) setAll({ from, spots }); });
    return () => { live = false; };
  }, [from]);
  const spots = useMemo(() => all.spots.filter((one) => !TRADE.includes(one.kind)).sort((a, b) => a.level - b.level || ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind)), [all]);
  const room = Math.max(3, Math.floor(height / (24.5 * unit))), wet = spots.filter((one) => one.level <= cm), dry = spots.filter((one) => one.level > cm), ahead = Math.min(dry.length, Math.max(room - wet.length, Math.floor(room * 0.4))), shown = [...wet.slice(-Math.max(0, room - ahead)), ...dry.slice(0, ahead)];
  return (
    <div className="spots-of" ref={box}>
      {all.from === from && !spots.length && <p className="hint">{s.t("Nenhuma escola, unidade de saúde ou serviço público daqui aparece na água desenhada.", "No school, health unit or public service here is within the water drawn on the map.")}</p>}
      {all.from === from && shown.map((one, i) => <div key={`${one.name}${one.kind}${one.level}${i}`} className={one.level <= cm ? "wet" : ""}><svg viewBox="0 0 24 24" aria-label={kinds[one.kind]}><path d={SIGNS[one.kind]} /></svg><span>{calledIn(s, one.name)}</span><em>{s.metres(one.level, false)}</em></div>)}
    </div>
  );
}
