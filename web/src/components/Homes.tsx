"use client";

import { count, metres } from "@/lib/format";
import { thingsOf } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { useSize } from "./ui";

/** Homes reached as the river goes up: at most, and the likely count under it. A click or a drag takes the river there. */
export function Homes({ place, cm, onMove }: { place: Place; cm: number; onMove: (cm: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), steps = place.steps.filter((s) => s.level >= place.flood - 100), from = steps[0].level, to = steps.at(-1)!.level, most = Math.max(...steps.map((s) => s.homeHigh), 10);
  const pad = { l: 58 * unit, r: 18 * unit, t: 14 * unit, b: 22 * unit }, x = (v: number) => pad.l + ((v - from) / (to - from)) * (width - pad.l - pad.r), y = (n: number) => pad.t + (1 - n / (most * 1.05)) * (height - pad.t - pad.b);
  const line = (key: "homeHigh" | "home") => steps.map((s, i) => `${i ? "L" : "M"}${x(s.level).toFixed(1)} ${y(s[key]).toFixed(1)}`).join("");
  const step = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000].find((s) => (most * 1.05) / s <= Math.max(2, height / (44 * unit))) ?? 50000, ticks = Array.from({ length: Math.floor((most * 1.05) / step) + 1 }, (_, i) => i * step);
  const each = (to - from) / 100 > 12 ? 200 : (to - from) / 100 > 5 ? 100 : 50, levels = Array.from({ length: Math.floor((to - from) / each) + 1 }, (_, i) => Math.ceil(from / each) * each + i * each).filter((l) => l <= to);
  const go = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(); onMove(Math.round(Math.min(to, Math.max(from, from + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (to - from))) / 10) * 10); };
  const at = Math.min(to, Math.max(from, cm)), here = steps.find((s) => s.level >= at) ?? steps.at(-1)!;
  return (
    <div ref={box} className="homes" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); go(e); }} onPointerMove={(e) => { if (e.buttons) go(e); }}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={`${thingsOf(place)} alcançadas em ${place.name} conforme o nível do rio`}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 8 * unit} y={y(t)} dy="0.35em" textAnchor="end">{count(t)}</text></g>)}
          {levels.map((l) => <text key={l} className="axis" x={x(l)} y={height - 7 * unit} textAnchor="middle">{metres(l, each % 100 !== 0)}</text>)}
          <path className="body" d={`${line("homeHigh")}L${x(to)} ${y(0)}L${x(from)} ${y(0)}Z`} />
          {place.steps[0].source !== "relief" && <path className="likely" d={line("home")} strokeDasharray={`${4 * unit} ${4 * unit}`} />}
          <path className="top" d={line("homeHigh")} />
          {place.floods.filter((f) => f.peak >= from && f.peak <= to).map((f) => <line key={f.start} className="flood" x1={x(f.peak)} x2={x(f.peak)} y1={y(0) - 7 * unit} y2={y(0)} />)}
          <g className="cross"><line x1={x(at)} x2={x(at)} y1={pad.t} y2={y(0)} /><circle cx={x(at)} cy={y(here.homeHigh)} r={4.5 * unit} /></g>
        </svg>
      )}
    </div>
  );
}
