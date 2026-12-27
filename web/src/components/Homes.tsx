"use client";

import { useId } from "react";
import { count, metres } from "@/lib/format";
import type { Place } from "@/lib/types";
import { curve, under } from "./chart";
import { useSize } from "./ui";

/** Homes reached as the river goes up: at most, and the likely count under it. A click or a drag takes the river there. */
export const Homes = ({ place, cm, onMove }: { place: Place; cm: number; onMove: (cm: number) => void }) => <Climbing steps={place.steps.filter((s) => s.level >= place.flood - 100)} cm={cm} likely={place.steps[0].source !== "relief"} marks={place.floods.map((f) => f.peak)} title={`Casas alcançadas em ${place.name} conforme o nível do rio`} onMove={onMove} />;

/** The same for one river or for all of them together, where `said` writes the level. */
export function Climbing({ steps, cm, likely, marks, title, said, by = 10, onMove }: { steps: { level: number; home: number; homeHigh: number }[]; cm: number; likely: boolean; marks: number[]; title: string; said?: (level: number) => string; by?: number; onMove: (cm: number) => void }) {
  const id = useId(), [box, { width, height, unit }] = useSize<HTMLDivElement>(), from = steps[0].level, to = steps.at(-1)!.level, most = Math.max(...steps.map((s) => s.homeHigh), 10);
  const pad = { l: 58 * unit, r: 18 * unit, t: 18 * unit, b: 22 * unit }, x = (v: number) => pad.l + ((v - from) / (to - from)) * (width - pad.l - pad.r), y = (n: number) => pad.t + (1 - n / (most * 1.05)) * (height - pad.t - pad.b);
  const dots = (key: "homeHigh" | "home") => steps.map((s) => ({ x: x(s.level), y: y(s[key]) }));
  const step = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000].find((s) => (most * 1.05) / s <= Math.max(2, height / (44 * unit))) ?? 50000, ticks = Array.from({ length: Math.floor((most * 1.05) / step) + 1 }, (_, i) => i * step);
  const each = said ? [100, 200, 500].find((e) => (e / (to - from)) * (width - pad.l - pad.r) > 62 * unit) ?? 1000 : (to - from) / 100 > 12 ? 200 : (to - from) / 100 > 5 ? 100 : 50, levels = Array.from({ length: Math.floor((to - from) / each) + 1 }, (_, i) => Math.ceil(from / each) * each + i * each).filter((l) => l <= to && (!said || l === from || l === to || (x(l) - x(from) > 86 * unit && x(to) - x(l) > 118 * unit)));
  const go = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(); onMove(Math.round(Math.min(to, Math.max(from, from + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (to - from))) / by) * by); };
  const at = Math.min(to, Math.max(from, cm)), here = steps.find((s) => s.level >= at) ?? steps.at(-1)!, before = steps.findLast((s) => s.level <= at) ?? here, on = y(here.level === before.level ? here.homeHigh : before.homeHigh + ((at - before.level) / (here.level - before.level)) * (here.homeHigh - before.homeHigh));
  return (
    <div ref={box} className="homes" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); go(e); }} onPointerMove={(e) => { if (e.buttons) go(e); }}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={title}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 12 * unit} y={y(t)} dy="0.35em" textAnchor="end">{count(t)}</text></g>)}
          {levels.map((l) => <text key={l} className="axis" x={x(l)} y={height - 7 * unit} textAnchor={said && l === to ? "end" : said && l === from ? "start" : "middle"}>{said ? said(l) : metres(l, each % 100 !== 0)}</text>)}
          <defs>
            <pattern id={`${id}l`} width={8} height={4 * unit} patternUnits="userSpaceOnUse"><rect width={8} height={Math.max(1, 1.15 * unit)} /></pattern>
            <linearGradient id={`${id}g`} x1={0} x2={0} y1={0} y2={1}><stop offset={0} stopColor="#fff" /><stop offset={1} stopColor="#fff" stopOpacity={0.15} /></linearGradient><mask id={`${id}m`} maskUnits="userSpaceOnUse" x={0} y={0} width={width} height={height}><path d={under(dots("homeHigh"), y(0))} fill={`url(#${id}g)`} /></mask>
            <clipPath id={`${id}c`}><rect x={0} y={0} width={x(at)} height={y(0)} /></clipPath>
          </defs>
          <g className="river"><g mask={`url(#${id}m)`}><rect className="body" width={width} height={y(0)} fill={`url(#${id}l)`} /><rect className="body on" width={x(at)} height={y(0)} fill={`url(#${id}l)`} /></g>
          <path className="top" d={curve(dots("homeHigh"))} /><path className="top on" d={curve(dots("homeHigh"))} clipPath={`url(#${id}c)`} /></g>
          {likely && <path className="likely" d={curve(dots("home"))} />}
          {marks.filter((m) => m >= from && m <= to).map((m, i) => <line key={`${m}${i}`} className="flood" x1={x(m)} x2={x(m)} y1={y(0) - 7 * unit} y2={y(0)} />)}
          <g className="cross"><line x1={x(at)} x2={x(at)} y1={pad.t} y2={y(0)} /><circle cx={x(at)} cy={on} r={3.2 * unit} /><text x={x(at) + (x(at) > width * 0.8 ? -10 : 10) * unit} y={Math.max(pad.t + 6 * unit, on - 10 * unit)} textAnchor={x(at) > width * 0.8 ? "end" : "start"}>até {count(here.homeHigh)}</text></g>
        </svg>
      )}
    </div>
  );
}
