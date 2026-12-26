"use client";

import { count, dayOf, hourOf, metres, month, span, weekday } from "@/lib/format";
import { stepAt } from "@/lib/risk";
import type { Past, Place } from "@/lib/types";
import { Ruler } from "./Ruler";
import { Fact, Scroll, useSize } from "./ui";

const HOUR = 3_600_000;
/** The river as it came, up to the hour on screen, and what had been forecast twelve hours before for each hour. */
export function PastChart({ past, place, at, onAt }: { past: Past; place: Place; at: number; onAt: (i: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), h = past.hours, start = h[0].at, end = h.at(-1)!.at;
  const all = h.flatMap((p) => [p.came, p.high]).filter((v) => v !== null), low = Math.max(0, Math.min(...all) - 40), high = Math.max(...all, place.flood) + 80;
  const pad = { l: 46 * unit, r: 14 * unit, t: 14 * unit, b: 22 * unit }, x = (t: number) => pad.l + ((t - start) / (end - start)) * (width - pad.l - pad.r), y = (v: number) => pad.t + (1 - (v - low) / (high - low)) * (height - pad.t - pad.b);
  const line = (key: "came" | "middle", to = h.length) => { let on = false; return h.slice(0, to).map((p) => { const v = p[key]; if (v === null) { on = false; return ""; } const s = `${on ? "L" : "M"}${x(p.at).toFixed(1)} ${y(v).toFixed(1)}`; on = true; return s; }).join(""); };
  const both = h.filter((p) => p.high !== null && p.middle !== null), fan = both.length ? `${both.map((p, i) => `${i ? "L" : "M"}${x(p.at).toFixed(1)} ${y(Math.max(p.high!, p.middle!)).toFixed(1)}`).join("")}${[...both].reverse().map((p) => `L${x(p.at).toFixed(1)} ${y(p.middle!).toFixed(1)}`).join("")}Z` : "";
  const step = [50, 100, 200, 500].find((s) => (high - low) / s <= Math.max(2, height / (46 * unit))) ?? 1000, ticks = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
  const days = h.filter((p) => new Date(p.at - 3 * HOUR).getUTCHours() === 0).map((p) => p.at);
  const go = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(), t = start + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (end - start); onAt(Math.min(h.length - 1, Math.max(0, Math.round((t - start) / HOUR)))); };
  return (
    <div ref={box} className="flow past" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); go(e); }} onPointerMove={(e) => { if (e.buttons) go(e); }}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={`Enchente de ${month(past.flood)} em ${place.name}: rio medido e previsão de 12 horas antes`}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 8 * unit} y={y(t)} dy="0.35em" textAnchor="end">{metres(t, false)}</text></g>)}
          {days.map((d) => <g key={d} className="grid"><line x1={x(d)} x2={x(d)} y1={pad.t} y2={height - pad.b} /><text x={x(d) + 6 * unit} y={height - 7 * unit}>{dayOf(d)}</text></g>)}
          <g className="limit flood"><line x1={pad.l} x2={width - pad.r} y1={y(place.flood)} y2={y(place.flood)} /><text x={pad.l + 6 * unit} y={y(place.flood) - 5 * unit}>Inundação {metres(place.flood, false)}</text></g>
          <path className="fan" d={fan} /><path className="told" d={line("middle")} strokeDasharray={`${4 * unit} ${4 * unit}`} />
          <path className="ghost" d={line("came")} /><path className="came" d={line("came", at + 1)} />
          <g className="cross"><line x1={x(h[at].at)} x2={x(h[at].at)} y1={pad.t} y2={height - pad.b} />{h[at].came !== null && <circle cx={x(h[at].at)} cy={y(h[at].came!)} r={4.5 * unit} />}</g>
        </svg>
      )}
    </div>
  );
}

/** What the gauge said last, up to an hour of the film. A gauge that died in the flood must not look like a dry street. */
export const lastSeen = (past: Past, at: number) => past.hours.slice(0, at + 1).findLast((p) => p.came !== null) ?? null;

export function PastSide({ past, place, at, playing, onPlay }: { past: Past; place: Place; at: number; playing: boolean; onPlay: () => void }) {
  const here = past.hours[at], seen = lastSeen(past, at), mute = here.came === null, first = past.hours.findIndex((p) => p.came !== null && p.came >= place.flood), start = past.hours[first]?.at ?? null, record = place.floods.find((f) => start !== null && Math.abs(f.start - start) < 48 * HOUR);
  const step = seen ? stepAt(place, seen.came!) : null, over = seen !== null && seen.came! >= place.flood;
  return (
    <>
      <header><div><h2>{place.name}, {month(past.flood)}</h2><p>{weekday(here.at)} de {month(past.flood).split(" ")[0]}, {hourOf(here.at)}</p></div><button type="button" className="play" onClick={onPlay}>{playing ? "Pausar" : at >= past.hours.length - 1 ? "Ver de novo" : "Assistir"}</button></header>
      <div className="stand">
        <Ruler place={place} cm={seen?.came ?? null} mute={mute} />
        <Scroll>
          <dl>
            {mute
              ? <Fact label="Rio nesta hora" big note={seen ? `A régua parou de enviar. A última leitura foi ${metres(seen.came!)}, às ${hourOf(seen.at)}.` : "A régua ainda não enviava leitura."}>régua muda</Fact>
              : <Fact label="Rio nesta hora" big note={over ? "Inundando" : start !== null && here.at < start ? `${span((start - here.at) / HOUR)} antes de inundar` : "Abaixo da inundação"}>{metres(here.came!)}</Fact>}
            <Fact label="O que a previsão dizia 12 horas antes" note={here.middle === null ? undefined : `Provável ${metres(here.middle)}`}>{here.high === null ? "sem previsão" : `até ${metres(Math.max(here.high, here.middle ?? 0))}`}</Fact>
            <Fact label={mute ? "Casas alcançadas na última leitura" : "Casas alcançadas"} note={step?.homeHigh ? `Mais provável: ${count(step.home)}${mute ? ". A água pode ter subido mais." : ""}` : undefined}>{step?.homeHigh ? `até ${count(step.homeHigh)}` : mute ? "não dá para saber" : "nenhuma"}</Fact>
            {record && (record.alarm !== null
              ? <Fact label="O alarme teria tocado" note={`Atenção ${span(record.attention!)} antes, observação ${span(record.observation!)} antes. Pico de ${metres(record.peak)}.`}>{span(record.alarm)} antes</Fact>
              : <Fact label="O alarme teria tocado" note={`Pico de ${metres(record.peak)}.`}>não a tempo</Fact>)}
          </dl>
          <p className="hint">Cada ano foi previsto só com o que o modelo aprendeu nos anos anteriores.</p>
        </Scroll>
      </div>
    </>
  );
}
