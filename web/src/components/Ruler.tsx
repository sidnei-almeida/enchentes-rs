"use client";

import { useEffect, useId, useState } from "react";
import { reaches } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { useSay } from "./Say";
import { spread, useSize } from "./ui";

/** The river's own ruler: a narrow column of water as high as the river is, with a tick for each mark that matters.
 * What the ticks are is told beside it, over the map, while the pointer is on it. */
export function Ruler({ place, cm, name, mute, ahead, onMove }: { place: Place; cm: number | null; /** What the water in it is: now, the peak, the level that is being tried. */ name: string; /** The gauge fell silent: this was its last level. */ mute?: boolean; /** What the forecast says: likely and at most. */ ahead?: [number, number] | null; onMove?: (cm: number) => void }) {
  const { t, metres, monthShort } = useSay(), [box, { width, height, unit }] = useSize<HTMLDivElement>(), id = useId(), wave = Math.max(1, width), [told, setTold] = useState<{ left: number; right: number; top: number } | null>(null);
  const lowest = Math.min(place.attention ?? place.flood, ...place.hours.map((h) => h[1])), bottom = Math.max(0, Math.floor((lowest - 150) / 500) * 500), top = Math.ceil((reaches(place) + 60) / 100) * 100;
  const pad = 16 * unit, inner = height - pad * 2, y = (v: number) => pad + inner * (1 - (v - bottom) / (top - bottom)), per = inner / ((top - bottom) / 100), every = per > 17 * unit ? 1 : per > 9 * unit ? 2 : 5;
  const metresUp = Array.from({ length: (top - bottom) / 100 + 1 }, (_, i) => bottom + i * 100), highest = [...place.floods].sort((a, b) => b.peak - a.peak).slice(0, 3), most = ahead && ahead[1] > (cm ?? 0) ? ahead[1] : null, calm = most !== null && most < place.flood;
  const marks = [
    { text: t("Nível de inundação", "Flood level"), value: place.flood, kind: "flood" }, ...(place.alert ? [{ text: t("Alerta", "Alert"), value: place.alert, kind: "alert" }] : []),
    ...(most !== null ? [{ text: t("Pode chegar a", "Could reach"), value: most, kind: calm ? "may calm" : "may" }] : []),
    ...highest.map((f) => ({ text: monthShort(f.top), value: f.peak, kind: "past" })),
  ];
  const show = () => { const r = box.current!.getBoundingClientRect(); setTold({ left: r.left, right: r.right, top: r.top }); };
  useEffect(() => {
    if (!told) return;
    const out = (e: Event) => { if (e.type === "scroll" || !box.current?.contains(e.target as Node)) setTold(null); };
    document.addEventListener("pointerdown", out); addEventListener("scroll", out, true);
    return () => { document.removeEventListener("pointerdown", out); removeEventListener("scroll", out, true); };
  }, [told, box]);
  const from = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(), v = bottom + (1 - (e.clientY - r.top - pad) / inner) * (top - bottom); onMove?.(Math.round(Math.min(top, Math.max(bottom, v)) / 10) * 10); };
  const key = (e: React.KeyboardEvent) => {
    const by = { ArrowUp: 10, ArrowRight: 10, ArrowDown: -10, ArrowLeft: -10, PageUp: 100, PageDown: -100 }[e.key];
    if (by && cm !== null) { e.preventDefault(); onMove?.(Math.min(top, Math.max(bottom, cm + by))); }
  };
  return (
    <div
      ref={box} className={`ruler ${onMove ? "moves" : ""}`} onPointerEnter={show} onPointerLeave={(e) => { if (e.pointerType === "mouse" && !e.buttons) setTold(null); }} onPointerUp={(e) => { if (e.pointerType === "mouse" && !e.currentTarget.contains(document.elementFromPoint(e.clientX, e.clientY))) setTold(null); }}
      {...(onMove && cm !== null ? { role: "slider", tabIndex: 0, "aria-label": t(`Nível do rio em ${place.name}`, `River level in ${place.name}`), "aria-valuemin": bottom / 100, "aria-valuemax": top / 100, "aria-valuenow": cm / 100, "aria-valuetext": metres(cm), onKeyDown: key, onFocus: show, onBlur: () => setTold(null),
        onPointerDown: (e: React.PointerEvent) => { e.currentTarget.setPointerCapture(e.pointerId); from(e); }, onPointerMove: (e: React.PointerEvent) => { if (e.buttons) from(e); } } : {})}
    >
      {height > 0 && (
        <svg width={width} height={height} aria-hidden={!!onMove} role={onMove ? undefined : "img"} aria-label={onMove ? undefined : `${t(`Régua do rio em ${place.name}`, `River gauge in ${place.name}`)}. ${cm === null ? "" : `${name}: ${metres(cm)}. `}${marks.map((m) => `${m.text}: ${metres(m.value, false)}`).join(". ")}`}>
          <defs>
            <clipPath id={`${id}c`}><rect width={width} height={height} /></clipPath>
            <linearGradient id={`${id}w`} gradientUnits="userSpaceOnUse" x1={0} x2={0} y1={0} y2={height}><stop className="shallow" offset={0} /><stop className="deep" offset={1} /></linearGradient>
          </defs>
          {most !== null && <rect className={calm ? "band calm" : "band"} width={width} y={y(most)} height={Math.max(0, y(Math.max(bottom, cm ?? bottom)) - y(most))} />}
          {cm !== null && (
            <g clipPath={`url(#${id}c)`}><g className={`water ${mute ? "mute" : ""}`} style={{ transform: `translateY(${y(cm)}px)`, "--wave": `${wave}px` } as React.CSSProperties}>
              {[0, 1, 2, 3, 4, 5].map((n) => { const d = `M${-wave} ${n * (7 + n * 1.6) * unit}${`q${wave / 4} ${-(2.2 - n * 0.3) * unit} ${wave / 2} 0t${wave / 2} 0`.repeat(2)}`; return n ? <path key={n} className="line" d={d} style={{ strokeOpacity: 0.3 - n * 0.05, animationDuration: `${7 + n * 1.5}s` }} /> : <path key={n} className="body" d={`${d}V${height * 2}H${-wave}Z`} fill={`url(#${id}w)`} />; })}
            </g></g>
          )}
          <path className="ticks" d={metresUp.map((m) => `M0 ${y(m)}h${((m / 100) % 5 ? 5 : 9) * unit}`).join("")} />
          {metresUp.map((m) => (m / 100) % every === 0 && <text key={m} className={`metre ${cm !== null && m < cm ? "in" : ""}`} x={14 * unit} y={y(m)} dy="0.35em">{m / 100}</text>)}
          {marks.map((m) => <line key={`${m.text}${m.value}`} className={`mark ${m.kind}`} x1={width - (m.kind === "past" ? 6 : 12) * unit} x2={width} y1={y(m.value)} y2={y(m.value)} />)}
          {cm !== null && <g className="level" style={{ transform: `translateY(${y(cm)}px)` }}><line x1={0} x2={width} y1={0} y2={0} />{onMove && <circle cx={width - 9 * unit} r={3.6 * unit} />}</g>}
        </svg>
      )}
      {told && height > 0 && <Labels at={told} height={height} unit={unit} marks={[...marks, ...(cm !== null ? [{ text: name, value: cm, kind: "self" }] : [])].map((m) => ({ ...m, y: y(m.value) }))} />}
    </div>
  );
}

/** The names of the marks, each one at its height, beside the ruler and over whatever is there: on the map, or on the right where there is no room for it. */
function Labels({ at, height, unit, marks }: { at: { left: number; right: number; top: number }; height: number; unit: number; marks: { text: string; value: number; kind: string; y: number }[] }) {
  const { metres } = useSay(), wide = 212 * unit, right = at.left < wide, gap = 19 * unit, near = 22 * unit, set = spread(marks, gap, height - 8 * unit), flip = (x: number) => (right ? x : wide - x);
  return (
    <svg className={`labels ${right ? "right" : ""}`} width={wide} height={height} style={{ left: right ? at.right : at.left - wide, top: at.top }} aria-hidden>
      {set.map((m) => (
        <g key={`${m.text}${m.value}`} className={`mark ${m.kind}`}>
          <path d={`M${flip(0)} ${m.y}L${flip(near * 0.55)} ${m.at}H${flip(near)}`} />
          <text x={flip(near + 6 * unit)} y={m.at} dy="0.35em" textAnchor={right ? "start" : "end"}>{m.text}<tspan dx={7 * unit}>{metres(m.value, m.kind === "self")}</tspan></text>
        </g>
      ))}
    </svg>
  );
}
