"use client";

import { useState } from "react";
import { isSparse, shownOf } from "@/lib/risk";
import type { Forecast, Hour } from "@/lib/types";
import { curve, River, Trace, type Dot } from "./chart";
import { useSay } from "./Say";
import { useSize } from "./ui";

const HOUR = 3_600_000;
type Line = { at: number; cm: number };
/** Broken where the gauge was silent for longer than three hours: a silence is not a straight line. One that is read twice a day is joined from reading to reading. */
function dotsOf(points: Line[], x: (t: number) => number, y: (v: number) => number): Dot[] {
  const gaps = points.slice(1).map((p, i) => p.at - points[i].at).sort((a, b) => a - b), most = (gaps[gaps.length >> 1] ?? HOUR) > 3 * HOUR ? 14.5 * HOUR : 3.5 * HOUR;
  return points.map((p, i) => ({ x: x(p.at), y: y(p.cm), gap: i > 0 && p.at - points[i - 1].at > most }));
}
/** A forecast goes on from the last reading if it was as fresh as this gauge gives them. */
const joins = (hours: Hour[], at: number, forecast: Forecast) => forecast.hour - at < (isSparse(hours) ? 14.5 : 6) * HOUR;
const midnightOf = (t: number) => Math.floor((t - 3 * HOUR) / (24 * HOUR)) * 24 * HOUR + 3 * HOUR;

/** The last three days of the river and the hours of the forecast. */
export function Flow({ hours, forecast, flood, alert, now, name }: { hours: Hour[]; forecast: Forecast | null; flood: number; alert: number | null; now: number; name: string }) {
  const { t: tr, metres, weekday, hourOf, upTo } = useSay(), [box, { width, height, unit }] = useSize<HTMLDivElement>(), [over, setOver] = useState<number | null>(null);
  const reach = forecast?.ahead.at(-1)?.h ?? 12, { start, end, seen } = shownOf(hours, forecast, now, reach + 1), last = seen.at(-1), sparse = isSparse(hours);
  const said = forecast ? forecast.ahead.map((a) => ({ at: forecast.hour + a.h * HOUR, cm: a.cm, high: a.high })).filter((p) => !last || p.at > last.at) : [];
  const all = [...seen.map((p) => p.cm), ...said.flatMap((p) => [p.cm, p.high])], least = Math.min(...all), most = Math.max(...all), near = most > flood * 0.55 || flood - most < 400;
  const low = Math.max(0, Math.floor((least - 30) / 50) * 50), high = near ? Math.max(flood + 60, most + 60) : Math.max(low + 200, most + (most - least) * 0.35 + 40);
  const pad = { l: 52 * unit, r: 18 * unit, t: 18 * unit, b: 24 * unit }, x = (t: number) => pad.l + ((t - start) / (end - start)) * (width - pad.l - pad.r), y = (v: number) => pad.t + (1 - (v - low) / (high - low)) * (height - pad.t - pad.b);
  const step = [20, 50, 100, 200, 300, 500].find((s) => (high - low) / s <= Math.max(2, height / (52 * unit))) ?? 1000, ticks = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
  const midnight = midnightOf, days = [1, 2, 3, 4, 5, 6, 7].map((d) => midnight(start) + d * 24 * HOUR).filter((t) => t < end);
  const points = [...seen, ...said], at = over === null ? null : points.reduce((a, b) => (Math.abs(b.at - over) < Math.abs(a.at - over) ? b : a), points[0]);
  // An old reading does not lead to the forecast: nobody knows what the river did in between.
  const from = last && forecast && joins(hours, last.at, forecast) ? [last] : [];
  const ahead = [...from.map((p) => ({ ...p, high: p.cm })), ...said], up = ahead.map((p) => ({ x: x(p.at), y: y(Math.max(p.high, p.cm)) })), fan = said.length ? `${curve(up)}L${[...ahead].reverse().map((p) => `${x(p.at).toFixed(1)} ${y(p.cm).toFixed(1)}`).join("L")}Z` : "";
  const peak = said.length ? said.reduce((a, b) => (b.high > a.high ? b : a)) : null, bottom = height - pad.b, day = 24 * HOUR;
  if (!hours.length) return <div ref={box} className="flow"><p className="empty">{tr(`A régua de ${name} não enviou leitura nos últimos dias.`, `The gauge in ${name} has sent no reading in the last few days.`)}</p></div>;
  return (
    <div ref={box} className="flow" onPointerMove={(e) => { const r = box.current!.getBoundingClientRect(); setOver(start + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (end - start)); }} onPointerLeave={() => setOver(null)}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={tr(`Nível do rio em ${name} nas últimas 72 horas e previsão de ${reach} horas`, `River level in ${name} over the last 72 hours, and the forecast for ${reach} hours`)}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 12 * unit} y={y(t)} dy="0.35em" textAnchor="end">{metres(t, false)}</text></g>)}
          {[midnight(start), ...days].map((d) => { const a = Math.max(d, start), b = Math.min(d + day, end); return <g key={d} className="grid">{d > start && <line x1={x(d)} x2={x(d)} y1={bottom} y2={bottom + 5 * unit} />}{b - a > 10 * HOUR && <text x={(x(a) + x(b)) / 2} y={height - 6 * unit} textAnchor="middle">{weekday(d + 12 * HOUR)}</text>}</g>; })}
          <g className={peak && peak.high < flood ? "calm" : undefined}><path className="fan" d={fan} />
          <River dots={dotsOf(seen, x, y)} bottom={bottom} width={width} flood={y(flood)} unit={unit} />{sparse && seen.filter((p) => p.at > start).map((p) => <circle key={p.at} className="read" cx={x(p.at)} cy={y(p.cm)} r={2 * unit} />)}
          {said.length > 0 && <><path className="most" d={curve(up)} /><path className="told" d={curve([...from, ...said].map((p) => ({ x: x(p.at), y: y(p.cm) })))} /></>}</g>
          {[[flood, tr("Inundação", "Flood level"), "flood"], [alert, tr("Alerta", "Alert level"), "alert"]].map(([v, text, kind]) => v !== null && (v as number) < high && (v as number) > low && <g key={kind} className={`limit ${kind}`}><line x1={pad.l} x2={width - pad.r} y1={y(v as number)} y2={y(v as number)} /><text x={pad.l + 6 * unit} y={y(v as number) - 6 * unit}>{text} {metres(v as number, false)}</text></g>)}
          {now <= end && <g className="now-line"><line x1={x(now)} x2={x(now)} y1={pad.t - 4 * unit} y2={bottom} /><text x={x(now) + 6 * unit} y={pad.t + 5 * unit}>{width - x(now) > 230 * unit ? tr("agora", "now") : ""}</text></g>}
          {peak && x(peak.at) - x(now) > 60 * unit && <g className={`peak ${peak.high < flood ? "calm" : ""}`}><circle cx={x(peak.at)} cy={y(peak.high)} r={2.8 * unit} /><text x={x(peak.at)} y={Math.max(11 * unit, y(peak.high) - 9 * unit)} textAnchor={x(peak.at) > width - 70 * unit ? "end" : "middle"}>{upTo(metres(peak.high))}</text></g>}
          {last && <><circle className="here" cx={x(last.at)} cy={y(last.cm)} r={3.2 * unit} /><text className="here-text" x={x(last.at) - 9 * unit} y={y(last.cm) - 9 * unit} textAnchor="end">{metres(last.cm)}</text></>}
          {at && <g className="cross"><line x1={x(at.at)} x2={x(at.at)} y1={pad.t} y2={bottom} /><circle cx={x(at.at)} cy={y(at.cm)} r={3.5 * unit} /></g>}
        </svg>
      )}
      {!near && <p className="far">{tr(`Inundação em ${metres(flood, false)}: ${metres(flood - most, false)} acima do topo deste gráfico`, `Flood level at ${metres(flood, false)}: ${metres(flood - most, false)} above the top of this chart`)}</p>}
      {at && <div className={`tip ${x(at.at) > width * 0.6 ? "left" : ""}`} style={{ left: x(at.at), top: pad.t }}><b>{metres(at.cm)}</b><span>{weekday(at.at)}, {hourOf(at.at)}{"high" in at ? tr(" · previsão", " · forecast") : ""}</span>{"high" in at && <span>{tr("pode chegar a", "could reach")} {metres(at.high as number)}</span>}</div>}
    </div>
  );
}

/** One place in a small frame, against its own flood level: all of them can be compared. `days` writes the days under it and the levels on it. */
export function Small({ hours, forecast, flood, usual, now, days = false }: { hours: Hour[]; forecast: Forecast | null; flood: number; usual: number; now: number; days?: boolean }) {
  const { t: tr, metres, dayName } = useSay(), [box, { width, height, unit }] = useSize<HTMLDivElement>(), { start, end, seen } = shownOf(hours, forecast, now, forecast?.ahead.at(-1)?.h ?? 12);
  const last = seen.at(-1), top = Math.max(flood + (flood - usual) * 0.08, ...seen.map((p) => p.cm), ...(forecast?.ahead.map((a) => a.high) ?? [])), low = Math.min(usual, ...seen.map((p) => p.cm), ...(forecast?.ahead.map((a) => a.cm) ?? [])) - (flood - usual) * 0.12;
  const head = (days ? 15 : 3) * unit, bottom = height - (days ? 17 : 1) * unit, x = (t: number) => ((t - start) / (end - start)) * width, y = (v: number) => head + (1 - (v - low) / (top - low)) * (bottom - head);
  // An old reading does not lead to the forecast.
  const said = forecast && last ? forecast.ahead.map((a) => ({ at: forecast.hour + a.h * HOUR, cm: a.cm, high: a.high })).filter((p) => p.at > last.at) : [], ahead = [...(said.length && joins(hours, last!.at, forecast!) ? [{ ...last!, high: last!.cm }] : []), ...said];
  const up = ahead.map((p) => ({ x: x(p.at), y: y(Math.max(p.high, p.cm)) })), fan = said.length ? `${curve(up)}L${[...ahead].reverse().map((p) => `${x(p.at).toFixed(1)} ${y(p.cm).toFixed(1)}`).join("L")}Z` : "", peak = said.reduce((a: (typeof said)[number] | null, p) => (a && a.high >= p.high ? a : p), null), hot = peak !== null && peak.high >= flood;
  const midnights = [1, 2, 3, 4, 5, 6, 7].map((d) => midnightOf(start) + d * 24 * HOUR).filter((t) => t < end), wide = 24 * HOUR;
  // The name of the flood level goes where no line passes: over it at one end or the other, or under it.
  const wall = y(flood), room = 74 * unit, free = (from: number, to: number, a: number, b: number) => ![...seen.map((p) => ({ x: x(p.at), y: y(p.cm) })), ...up].some((p) => p.x >= from && p.x <= to && p.y > a && p.y < b), over = [wall - 17 * unit, wall + 1] as const;
  const name = free(0, room, ...over) ? { x: 0, y: wall - 5 * unit, end: false } : free(width - room, width, ...over) ? { x: width, y: wall - 5 * unit, end: true } : free(width - room, width, wall, wall + 16 * unit) ? { x: width, y: wall + 12 * unit, end: true } : free(0, room, wall, wall + 16 * unit) ? { x: 0, y: wall + 12 * unit, end: false } : null;
  return (
    <div ref={box} className="small">
      {!last && <em>{tr("sem leitura", "no reading")}</em>}
      {width > 0 && height > 20 && last && (
        <svg width={width} height={height} aria-hidden>
          {days && <g className="grid"><line x1={0} x2={width} y1={bottom} y2={bottom} />{midnights.map((t) => <line key={t} x1={x(t)} x2={x(t)} y1={head} y2={bottom} />)}
            {[midnightOf(start), ...midnights].map((t) => { const a = Math.max(x(t), 0), b = Math.min(x(t + wide), width); return b - a > 24 * unit && <text key={t} className={now >= t && now < t + wide ? "today" : ""} x={(a + b) / 2} y={height - 3 * unit} textAnchor="middle">{now >= t && now < t + wide ? tr("hoje", "today") : dayName(t + 12 * HOUR)}</text>; })}</g>}
          <g className={hot ? undefined : "calm"}><path className="fan" d={fan} /></g>
          <Trace dots={dotsOf(seen, x, y)} bottom={bottom} width={width} flood={y(flood)} unit={unit} />
          {isSparse(hours) && seen.filter((p) => p.at > start).map((p) => <circle key={p.at} className="read" cx={x(p.at)} cy={y(p.cm)} r={1.5 * unit} />)}
          <line className="limit" x1={0} x2={width} y1={y(flood)} y2={y(flood)} />
          <g className={hot ? undefined : "calm"}><path className="most" d={curve(up)} /></g>
          {days && <line className="at" x1={x(last.at)} x2={x(last.at)} y1={y(last.cm)} y2={bottom} />}
          <circle className="here" cx={x(last.at)} cy={y(last.cm)} r={2.4 * unit} />
          {days && name && <text className="level" x={name.x} y={name.y} textAnchor={name.end ? "end" : "start"}>{tr("inunda", "flood")} {metres(flood, false)}</text>}
          {days && peak && up.length > 0 && <g className={`peak ${hot ? "" : "calm"}`}><circle cx={x(peak.at)} cy={y(Math.max(peak.high, peak.cm))} r={2 * unit} /></g>}
        </svg>
      )}
    </div>
  );
}
