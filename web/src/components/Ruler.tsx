"use client";

import { metres } from "@/lib/format";
import { reaches } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { spread, useSize } from "./ui";

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "short", year: "numeric", timeZone: "America/Sao_Paulo" });

/** The river's own ruler, standing in the water: the level now, the marks that matter and how high the great floods came. */
export function Ruler({ place, cm, mute, ahead, onMove }: { place: Place; cm: number | null; /** The gauge fell silent: this was its last level. */ mute?: boolean; /** What the forecast says: likely and at most. */ ahead?: [number, number] | null; onMove?: (cm: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>();
  const lowest = Math.min(place.attention ?? place.flood, ...place.hours.map((h) => h[1])), bottom = Math.max(0, Math.floor((lowest - 150) / 500) * 500), top = Math.ceil((reaches(place) + 60) / 100) * 100;
  const pad = 14 * unit, inner = height - pad * 2, y = (v: number) => pad + inner * (1 - (v - bottom) / (top - bottom));
  const post = { x: 34 * unit, w: 44 * unit }, right = post.x + post.w, per = inner / ((top - bottom) / 100), every = per > 17 * unit ? 1 : per > 9 * unit ? 2 : 5;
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
          <rect className="post" x={post.x} y={y(top)} width={post.w} height={inner} />
          {metresUp.map((m) => (
            <g key={m} className={(m / 100) % 2 ? "odd" : "even"}>
              {[0, 40, 80].map((t) => <rect key={t} className="tooth" x={post.x} y={y(m + t + 20)} width={post.w * (t === 40 ? 0.38 : 0.55)} height={Math.max(1, per * 0.2)} />)}
              {(m / 100) % every === 0 && <text className="metre" x={post.x - 7 * unit} y={y(m)} dy="0.35em" textAnchor="end">{m / 100}</text>}
            </g>
          ))}
          {ahead && ahead[1] > bottom && <><rect className="most" x={post.x} width={post.w} y={y(ahead[1])} height={Math.max(2, y(Math.max(bottom, Math.min(ahead[0], ahead[1]))) - y(ahead[1]))} /><line className="most-line" x1={post.x} x2={right + 6 * unit} y1={y(ahead[1])} y2={y(ahead[1])} /></>}
          {cm !== null && <rect className={`water ${mute ? "mute" : cm >= place.flood ? "over" : ""}`} x={0} width={right + 10 * unit} y={y(cm)} height={Math.max(0, y(bottom) - y(cm) + pad)} />}
          {marks.map((m) => (
            <g key={`${m.text}${m.value}`} className={`mark ${m.kind}`}>
              <path d={`M${post.x} ${m.y}H${right + 8 * unit}L${right + 16 * unit} ${m.at}h${5 * unit}`} />
              <text x={right + 25 * unit} y={m.at} dy="0.35em">{m.text} <tspan>{metres(m.value, false)}</tspan></text>
            </g>
          ))}
          {cm !== null && <g className="level"><line x1={0} x2={right + 10 * unit} y1={y(cm)} y2={y(cm)} />{onMove && <rect x={post.x - 4 * unit} y={y(cm) - 7 * unit} width={post.w + 8 * unit} height={14 * unit} rx={3 * unit} />}</g>}
        </svg>
      )}
    </div>
  );
}
