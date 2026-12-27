"use client";

import { useId } from "react";
import { metres } from "@/lib/format";
import { reaches } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { pitch, spread, useSize } from "./ui";

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "short", year: "numeric", timeZone: "America/Sao_Paulo" });

/** The river's own ruler, standing in the water: the level now, the marks that matter and how high the great floods came. */
export function Ruler({ place, cm, mute, ahead, onMove }: { place: Place; cm: number | null; /** The gauge fell silent: this was its last level. */ mute?: boolean; /** What the forecast says: likely and at most. */ ahead?: [number, number] | null; onMove?: (cm: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), id = useId();
  const lowest = Math.min(place.attention ?? place.flood, ...place.hours.map((h) => h[1])), bottom = Math.max(0, Math.floor((lowest - 150) / 500) * 500), top = Math.ceil((reaches(place) + 60) / 100) * 100;
  const pad = 14 * unit, inner = height - pad * 2, y = (v: number) => pad + inner * (1 - (v - bottom) / (top - bottom));
  const step = pitch(unit), across = Math.max(4, Math.round((30 * unit) / step)) * step, post = { x: Math.round(30 * unit), w: across }, right = post.x + post.w - 2, base = Math.round(y(bottom)), per = inner / ((top - bottom) / 100), every = per > 17 * unit ? 1 : per > 9 * unit ? 2 : 5;
  /** Whole lights only. */
  const lit = (v: number) => base - Math.round((base - y(Math.min(top, Math.max(bottom, v)))) / step) * step, hot = lit(place.flood), now = cm === null ? base : lit(cm), may = ahead ? Math.min(now, lit(ahead[1])) : now;
  const column = (kind: string, from: number, to: number) => from < to && <rect key={kind} className={kind} x={post.x} width={post.w} y={from} height={to - from} fill={`url(#${id}${kind})`} />;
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
          <defs>{["off", "wet", "mute", "over", "may", "calm"].map((kind) => <pattern key={kind} id={`${id}${kind}`} className={kind} x={post.x} y={base} width={step} height={step} patternUnits="userSpaceOnUse"><rect y={2} width={step - 2} height={step - 2} /></pattern>)}</defs>
          {column("off", lit(top), may)}{column("calm", Math.max(may, hot), now)}{column("may", may, Math.min(hot, now))}{column("over", now, mute ? now : hot)}{column(mute ? "mute" : "wet", mute ? now : Math.max(now, hot), base)}
          {metresUp.map((m) => (m / 100) % every === 0 && <text key={m} className={`metre ${cm !== null && m < cm ? "in" : ""}`} x={post.x - 8 * unit} y={y(m)} dy="0.35em" textAnchor="end">{m / 100}</text>)}
          {marks.map((m) => (
            <g key={`${m.text}${m.value}`} className={`mark ${m.kind}`}>
              <path d={`M${right} ${m.y}h${6 * unit}L${right + 13 * unit} ${m.at}h${4 * unit}`} />
              <text x={right + 21 * unit} y={m.at} dy="0.35em">{m.text} <tspan>{metres(m.value, false)}</tspan></text>
            </g>
          ))}
          {cm !== null && <g className="level" style={{ transform: `translateY(${y(cm)}px)` }}>{onMove ? <><line x1={post.x - 4 * unit} x2={right + 6 * unit} y1={0} y2={0} /><rect x={post.x - 4 * unit} y={-4 * unit} width={right - post.x + 8 * unit} height={8 * unit} /></> : <line x1={post.x - 4 * unit} x2={right + 6 * unit} y1={0} y2={0} />}</g>}
        </svg>
      )}
    </div>
  );
}
