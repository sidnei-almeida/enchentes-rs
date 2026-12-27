"use client";

import { useMemo, useState } from "react";
import { count, hourOf } from "@/lib/format";
import type { Hour } from "@/lib/types";
import { useSize } from "./ui";

const HOUR = 3_600_000, GAP = 8 * HOUR;
const said = (v: number) => (Math.abs(v) < 0.5 ? "parado" : `${v > 0 ? "+" : "−"}${count(Math.abs(v))} cm`);

/** How much the river went up or down in each of the last 24 hours that were measured. Between two readings it is taken as steady. */
export function Pace({ hours }: { hours: Hour[] }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), [over, setOver] = useState<number | null>(null);
  const each = useMemo(() => {
    const end = hours.at(-1)?.[0]; if (!end) return [];
    const at = (t: number) => { const i = hours.findIndex((h) => h[0] >= t); if (i < 0) return null; if (hours[i][0] === t) return hours[i][1]; const a = hours[i - 1], b = hours[i]; return !a || b[0] - a[0] > GAP ? null : a[1] + ((b[1] - a[1]) * (t - a[0])) / (b[0] - a[0]); };
    return Array.from({ length: 24 }, (_, i) => { const t = end - (23 - i) * HOUR, a = at(t - HOUR), b = at(t); return { t, by: a === null || b === null ? null : b - a }; });
  }, [hours]);
  const known = each.flatMap((e) => e.by ?? []), up = Math.max(0, ...known), down = Math.max(0, ...known.map((v) => -v)), whole = Math.max(4, up + down), pad = 5 * unit, zero = pad + (height - pad * 2) * (up + (whole - up - down) / 2) / whole, y = (v: number) => zero - (v / whole) * (height - pad * 2), x = (i: number) => ((i + 0.5) / 24) * width, chosen = over === null ? null : each[over];
  if (!known.length) return null;
  const top = each.reduce((a, b) => (Math.abs(b.by ?? 0) > Math.abs(a.by ?? 0) ? b : a));
  return (
    <figure className="pace">
      <figcaption><span>Hora a hora, 24 h</span><em>{chosen ? `${hourOf(chosen.t)}  ${chosen.by === null ? "sem leitura" : said(chosen.by)}` : Math.abs(top.by ?? 0) < 0.5 ? "parado" : `até ${said(top.by!)} às ${hourOf(top.t)}`}</em></figcaption>
      <div ref={box} onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setOver(Math.min(23, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * 24)))); }} onPointerLeave={() => setOver(null)}>
        {height > 0 && (
          <svg width={width} height={height} role="img" aria-label={`Variação do rio em cada uma das últimas 24 horas. A mais forte foi ${said(top.by ?? 0)}, às ${hourOf(top.t)}.`}>
            <line className="base" x1={0} x2={width} y1={zero} y2={zero} />
            {each.map((e, i) => e.by !== null && <g key={e.t} className={`${e.by > 0.5 ? "up" : e.by < -0.5 ? "down" : ""} ${over === i ? "on" : ""}`}>{Math.abs(e.by) >= 0.5 && <line x1={x(i)} x2={x(i)} y1={zero} y2={y(e.by)} />}<circle cx={x(i)} cy={y(e.by)} r={(over === i ? 2.6 : 1.7) * unit} /></g>)}
          </svg>
        )}
      </div>
    </figure>
  );
}
