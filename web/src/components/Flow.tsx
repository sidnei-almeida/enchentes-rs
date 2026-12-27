"use client";

import { useState } from "react";
import { hourOf, metres, weekday } from "@/lib/format";
import type { Forecast, Hour } from "@/lib/types";
import { curve, River, type Dot } from "./chart";
import { useSize } from "./ui";

const HOUR = 3_600_000;
type Line = { at: number; cm: number };
/** Broken where the gauge was silent for longer than three hours: a silence is not a straight line. */
const dotsOf = (points: Line[], x: (t: number) => number, y: (v: number) => number): Dot[] => points.map((p, i) => ({ x: x(p.at), y: y(p.cm), gap: i > 0 && p.at - points[i - 1].at > 3.5 * HOUR }));

/** The last three days of the river and the hours of the forecast. */
export function Flow({ hours, forecast, flood, alert, now, name }: { hours: Hour[]; forecast: Forecast | null; flood: number; alert: number | null; now: number; name: string }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), [over, setOver] = useState<number | null>(null);
  const start = now - 72 * HOUR, reach = forecast?.ahead.at(-1)?.h ?? 12, end = now + (reach + 1) * HOUR, seen = hours.filter(([at]) => at >= start).map(([at, cm]) => ({ at, cm })), last = seen.at(-1);
  const said = forecast ? forecast.ahead.map((a) => ({ at: forecast.hour + a.h * HOUR, cm: a.cm, high: a.high })).filter((p) => !last || p.at > last.at) : [];
  const all = [...seen.map((p) => p.cm), ...said.flatMap((p) => [p.cm, p.high])], least = Math.min(...all), most = Math.max(...all), near = most > flood * 0.55 || flood - most < 400;
  const low = Math.max(0, Math.floor((least - 30) / 50) * 50), high = near ? Math.max(flood + 60, most + 60) : Math.max(low + 200, most + (most - least) * 0.35 + 40);
  const pad = { l: 52 * unit, r: 18 * unit, t: 18 * unit, b: 24 * unit }, x = (t: number) => pad.l + ((t - start) / (end - start)) * (width - pad.l - pad.r), y = (v: number) => pad.t + (1 - (v - low) / (high - low)) * (height - pad.t - pad.b);
  const step = [20, 50, 100, 200, 300, 500].find((s) => (high - low) / s <= Math.max(2, height / (52 * unit))) ?? 1000, ticks = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
  const midnight = (t: number) => Math.floor((t - 3 * HOUR) / (24 * HOUR)) * 24 * HOUR + 3 * HOUR, days = [1, 2, 3, 4, 5].map((d) => midnight(start) + d * 24 * HOUR).filter((t) => t < end);
  const points = [...seen, ...said], at = over === null ? null : points.reduce((a, b) => (Math.abs(b.at - over) < Math.abs(a.at - over) ? b : a), points[0]);
  // An old reading does not lead to the forecast: nobody knows what the river did in between.
  const from = last && forecast && forecast.hour - last.at < 6 * HOUR ? [last] : [];
  const ahead = [...from.map((p) => ({ ...p, high: p.cm })), ...said], up = ahead.map((p) => ({ x: x(p.at), y: y(Math.max(p.high, p.cm)) })), fan = said.length ? `${curve(up)}L${[...ahead].reverse().map((p) => `${x(p.at).toFixed(1)} ${y(p.cm).toFixed(1)}`).join("L")}Z` : "";
  const peak = said.length ? said.reduce((a, b) => (b.high > a.high ? b : a)) : null, bottom = height - pad.b, day = 24 * HOUR;
  if (!hours.length) return <div ref={box} className="flow"><p className="empty">A régua de {name} não enviou leitura nos últimos dias.</p></div>;
  return (
    <div ref={box} className="flow" onPointerMove={(e) => { const r = box.current!.getBoundingClientRect(); setOver(start + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (end - start)); }} onPointerLeave={() => setOver(null)}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={`Nível do rio em ${name} nas últimas 72 horas e previsão de ${reach} horas`}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 12 * unit} y={y(t)} dy="0.35em" textAnchor="end">{metres(t, false)}</text></g>)}
          {[midnight(start), ...days].map((d) => { const a = Math.max(d, start), b = Math.min(d + day, end); return <g key={d} className="grid">{d > start && <line x1={x(d)} x2={x(d)} y1={bottom} y2={bottom + 5 * unit} />}{b - a > 10 * HOUR && <text x={(x(a) + x(b)) / 2} y={height - 6 * unit} textAnchor="middle">{weekday(d + 12 * HOUR)}</text>}</g>; })}
          <g className={peak && peak.high < flood ? "calm" : undefined}><path className="fan" d={fan} />
          <River dots={dotsOf(seen, x, y)} bottom={bottom} width={width} flood={y(flood)} unit={unit} />
          {said.length > 0 && <><path className="most" d={curve(up)} /><path className="told" d={curve([...from, ...said].map((p) => ({ x: x(p.at), y: y(p.cm) })))} /></>}</g>
          {[[flood, "Inundação", "flood"], [alert, "Alerta", "alert"]].map(([v, text, kind]) => v !== null && (v as number) < high && (v as number) > low && <g key={kind} className={`limit ${kind}`}><line x1={pad.l} x2={width - pad.r} y1={y(v as number)} y2={y(v as number)} /><text x={pad.l + 6 * unit} y={y(v as number) - 6 * unit}>{text} {metres(v as number, false)}</text></g>)}
          <g className="now-line"><line x1={x(now)} x2={x(now)} y1={pad.t - 4 * unit} y2={bottom} /><text x={x(now) + 6 * unit} y={pad.t + 5 * unit}>agora</text></g>
          {peak && x(peak.at) - x(now) > 60 * unit && <g className={`peak ${peak.high < flood ? "calm" : ""}`}><circle cx={x(peak.at)} cy={y(peak.high)} r={2.8 * unit} /><text x={x(peak.at)} y={Math.max(11 * unit, y(peak.high) - 9 * unit)} textAnchor={x(peak.at) > width - 70 * unit ? "end" : "middle"}>até {metres(peak.high)}</text></g>}
          {last && <><circle className="here" cx={x(last.at)} cy={y(last.cm)} r={3.2 * unit} /><text className="here-text" x={x(last.at) - 9 * unit} y={y(last.cm) - 9 * unit} textAnchor="end">{metres(last.cm)}</text></>}
          {at && <g className="cross"><line x1={x(at.at)} x2={x(at.at)} y1={pad.t} y2={bottom} /><circle cx={x(at.at)} cy={y(at.cm)} r={3.5 * unit} /></g>}
        </svg>
      )}
      {!near && <p className="far">Inundação em {metres(flood, false)}: {metres(flood - most, false)} acima do topo deste gráfico</p>}
      {at && <div className={`tip ${x(at.at) > width * 0.6 ? "left" : ""}`} style={{ left: x(at.at), top: pad.t }}><b>{metres(at.cm)}</b><span>{weekday(at.at)}, {hourOf(at.at)}{"high" in at ? " · previsão" : ""}</span>{"high" in at && <span>pode chegar a {metres(at.high as number)}</span>}</div>}
    </div>
  );
}

/** One place in a small frame, against its own flood level: all of them can be compared. */
export function Small({ hours, forecast, flood, usual, now }: { hours: Hour[]; forecast: Forecast | null; flood: number; usual: number; now: number }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), start = now - 72 * HOUR, end = now + (forecast?.ahead.at(-1)?.h ?? 12) * HOUR;
  const seen = hours.filter(([at]) => at >= start).map(([at, cm]) => ({ at, cm })), last = seen.at(-1), top = Math.max(flood * 1.08, ...seen.map((p) => p.cm), ...(forecast?.ahead.map((a) => a.high) ?? [])), low = Math.min(usual, ...seen.map((p) => p.cm)) - (flood - usual) * 0.12;
  const x = (t: number) => ((t - start) / (end - start)) * width, y = (v: number) => 3 * unit + (1 - (v - low) / (top - low)) * (height - 4 * unit);
  return (
    <div ref={box} className="small">
      {!last && <em>sem leitura</em>}
      {width > 0 && last && (
        <svg width={width} height={height} aria-hidden>
          <River dots={dotsOf(seen, x, y)} bottom={height} width={width} flood={y(flood)} unit={unit} thick={1.6} />
          <line className="limit" x1={0} x2={width} y1={y(flood)} y2={y(flood)} />
          {forecast && <path className="told" d={curve([...(forecast.hour - last.at < 6 * HOUR ? [{ x: x(last.at), y: y(last.cm) }] : []), ...forecast.ahead.map((a) => ({ x: x(forecast.hour + a.h * HOUR), y: y(a.high) })).filter((d) => d.x > x(last.at))])} />}
          <circle className="here" cx={x(last.at)} cy={y(last.cm)} r={2.1 * unit} />
        </svg>
      )}
    </div>
  );
}
