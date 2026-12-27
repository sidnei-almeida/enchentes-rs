"use client";

import { useId } from "react";
import { metres } from "@/lib/format";
import { reaches } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { spread, useSize } from "./ui";

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "short", year: "numeric", timeZone: "America/Sao_Paulo" });

/** The river's own ruler, standing in the water: the level now, the marks that matter and how high the great floods came. */
export function Ruler({ place, cm, mute, ahead, onMove }: { place: Place; cm: number | null; /** The gauge fell silent: this was its last level. */ mute?: boolean; /** What the forecast says: likely and at most. */ ahead?: [number, number] | null; onMove?: (cm: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), id = useId(), wave = 44 * unit;
  const lowest = Math.min(place.attention ?? place.flood, ...place.hours.map((h) => h[1])), bottom = Math.max(0, Math.floor((lowest - 150) / 500) * 500), top = Math.ceil((reaches(place) + 60) / 100) * 100;
  const pad = 14 * unit, inner = height - pad * 2, y = (v: number) => pad + inner * (1 - (v - bottom) / (top - bottom));
  const post = { x: 30 * unit, w: 30 * unit }, right = post.x + post.w, per = inner / ((top - bottom) / 100), every = per > 17 * unit ? 1 : per > 9 * unit ? 2 : 5;
  const metresUp = Array.from({ length: (top - bottom) / 100 }, (_, i) => bottom + i * 100);
  const highest = [...place.floods].sort((a, b) => b.peak - a.peak).slice(0, 3);
  const marks = spread([
    { y: y(place.flood), text: "Inundação", value: place.flood, kind: "flood" }, ...(place.alert ? [{ y: y(place.alert), text: "Alerta", value: place.alert, kind: "alert" }] : []),
    ...highest.map((f) => ({ y: y(f.peak), text: MONTH.format(f.top).replace(" de ", " ").replace(".", ""), value: f.peak, kind: "past" })),
  ], 15 * unit, height - 6 * unit);
  const from = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(), v = bottom + (1 - (e.clientY - r.top - pad) / inner) * (top - bottom); onMove?.(Math.round(Math.min(top, Math.max(bottom, v)) / 10) * 10); };
  const key = (e: React.KeyboardEvent) => {
    const by = { ArrowUp: 10, ArrowRight: 10, ArrowDown: -10, ArrowLeft: -10, PageUp: 100, PageDown: -100 }[e.key];
    if (by && cm !== null) { e.preventDefault(); onMove?.(Math.min(top, Math.max(bottom, cm + by))); }
  };
  return (
    <div
      ref={box} className={`ruler ${onMove ? "moves" : ""}`}
      {...(onMove && cm !== null ? { role: "slider", tabIndex: 0, "aria-label": `Nível do rio em ${place.name}`, "aria-valuemin": bottom / 100, "aria-valuemax": top / 100, "aria-valuenow": cm / 100, "aria-valuetext": metres(cm), onKeyDown: key,
        onPointerDown: (e: React.PointerEvent) => { e.currentTarget.setPointerCapture(e.pointerId); from(e); }, onPointerMove: (e: React.PointerEvent) => { if (e.buttons) from(e); } } : {})}
    >
      {height > 0 && (
        <svg width={width} height={height} aria-hidden={!!onMove} role={onMove ? undefined : "img"} aria-label={onMove ? undefined : `Régua do rio em ${place.name}${cm === null ? "" : `: ${metres(cm)}`}`}>
          <defs><clipPath id={id}><rect x={0} y={0} width={right} height={y(bottom) + pad} /></clipPath></defs>
          <path className="staff" d={`M${right} ${y(top)}V${y(bottom)}`} />
          <path className="ticks" d={metresUp.map((m) => `M${right} ${y(m)}h${-post.w * ((m / 100) % 5 ? 0.42 : 0.7)}${per > 13 * unit ? `M${right} ${y(m + 50)}h${-post.w * 0.2}` : ""}`).join("")} />
          {ahead && ahead[1] > bottom && <g className={ahead[1] < place.flood ? "calm" : undefined}><rect className="most" x={right - 3 * unit} width={3 * unit} y={y(ahead[1])} height={Math.max(2, y(Math.max(bottom, Math.min(ahead[0], ahead[1]))) - y(ahead[1]))} /><line className="most-line" x1={right - post.w * 0.7} x2={right + 6 * unit} y1={y(ahead[1])} y2={y(ahead[1])} /></g>}
          {cm !== null && <g clipPath={`url(#${id})`}><g className={`water ${mute ? "mute" : cm >= place.flood ? "over" : ""}`} style={{ transform: `translateY(${y(cm)}px)` }}><path d={`M${-wave} 0${`q${wave / 4} ${-2.4 * unit} ${wave / 2} 0t${wave / 2} 0`.repeat(4)}V${height * 2}H${-wave}Z`} style={{ "--wave": `${wave}px` } as React.CSSProperties} /></g></g>}
          {metresUp.map((m) => (m / 100) % every === 0 && <text key={m} className={`metre ${cm !== null && m < cm ? "in" : ""}`} x={post.x - 8 * unit} y={y(m)} dy="0.35em" textAnchor="end">{m / 100}</text>)}
          {marks.map((m) => (
            <g key={`${m.text}${m.value}`} className={`mark ${m.kind}`}>
              <path d={`M${right} ${m.y}h${6 * unit}L${right + 13 * unit} ${m.at}h${4 * unit}`} />
              <text x={right + 21 * unit} y={m.at} dy="0.35em">{m.text} <tspan>{metres(m.value, false)}</tspan></text>
            </g>
          ))}
          {cm !== null && <g className="level" style={{ transform: `translateY(${y(cm)}px)` }}>{onMove ? <><line x1={0} x2={right + 6 * unit} y1={0} y2={0} /><rect x={post.x + 2 * unit} y={-5 * unit} width={post.w - 4 * unit} height={10 * unit} rx={5 * unit} /></> : <line x1={0} x2={right + 6 * unit} y1={0} y2={0} />}</g>}
        </svg>
      )}
    </div>
  );
}
