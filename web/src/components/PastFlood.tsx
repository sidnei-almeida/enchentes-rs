"use client";


import { lastSeen, long, momentsOf, river, topOf, type Moment } from "@/lib/film";
import { isRelief, namesOf, stepAt } from "@/lib/risk";
import type { Say } from "@/lib/say";
import type { Film, Flood, Hour, Place } from "@/lib/types";
import { useMemo } from "react";
import { Cursor, curve, River, Reveal } from "./chart";
import { Pace } from "./Pace";
import { Ruler } from "./Ruler";
import { Icon } from "./Icon";
import { useSay } from "./Say";
import { Way } from "./Side";
import { Others } from "./Spots";
import { Card, Fact, Scroll, useSize } from "./ui";
import { Who, type Towns } from "./Who";

const HOUR = 3_600_000;
/** The day of the top, or only the month where the gauge died before it. */
const dayOfTop = (s: Say, f: Flood) => (f.timed ? s.dateOf(f.top) : s.monthOf(f.top));
export const filmOf = (films: Film[], flood: Flood) => films.find((f) => Math.abs(f.start - flood.start) < 40 * HOUR) ?? null;
export const isGreat = (f: Flood) => Math.abs(f.start - Date.parse("2024-05-01T00:00:00-03:00")) < 72 * HOUR;

/** Every flood on record at a gauge, as high as it went over the flood level. */
export function Record({ place, chosen, onChoose }: { place: Place; chosen: Flood; onChoose: (f: Flood) => void }) {
  const s = useSay(), { t, metres } = s, most = Math.max(...place.floods.map((f) => f.peak - place.flood), 100), year = (f: Flood) => new Date(f.top - 3 * HOUR).getUTCFullYear(), gap = Math.ceil(place.floods.length / 9);
  // A year is written under its first flood, unless the one before it is too close.
  const written = place.floods.reduce((all: number[], f, i) => ((i === 0 || year(f) !== year(place.floods[i - 1])) && (!all.length || i - all.at(-1)! >= gap) ? [...all, i] : all), []);
  return (
    <div className="ages" role="group" aria-label={t(`Enchentes no registro de ${place.name}`, `Floods on record in ${place.name}`)}>
      {place.floods.map((f, i) => (
        <button key={f.start} type="button" aria-pressed={f.start === chosen.start} aria-label={`${dayOfTop(s, f)}, ${t("pico de", "peak of")} ${metres(f.peak)}`} onClick={() => onChoose(f)}>
          <i style={{ height: `${Math.max(4, ((f.peak - place.flood) / most) * 100)}%` }} />
          <small>{written.includes(i) ? year(f) : ""}</small>
          <span className="tip">{dayOfTop(s, f)}<b>{metres(f.peak)}</b></span>
        </button>
      ))}
    </div>
  );
}

/** The river as it came, up to the hour on screen, and what had been forecast twelve hours before for each hour. */
export function PastChart({ film, place, moments, at, title, onAt }: { film: Film; place: Place; moments: Moment[]; /** With none the whole flood is drawn. */ at: number | null; title: string; onAt: (i: number) => void }) {
  const { t: tr, metres, dayOf } = useSay(), [box, { width, height, unit }] = useSize<HTMLDivElement>(), start = film.begins, h = river(film).map((came, i) => ({ at: start + i * HOUR, came, middle: film.middle?.[i] ?? null, high: film.high?.[i] ?? null })), end = h.at(-1)!.at;
  const all = h.flatMap((p) => [p.came, p.high]).filter((v) => v !== null), low = Math.max(0, Math.min(...all) - 40), high = Math.max(...all, place.flood) + 80;
  const pad = { l: 52 * unit, r: 16 * unit, t: 16 * unit, b: 24 * unit }, x = (t: number) => pad.l + ((t - start) / (end - start)) * (width - pad.l - pad.r), y = (v: number) => pad.t + (1 - (v - low) / (high - low)) * (height - pad.t - pad.b);
  const dots = (key: "came" | "middle" | "high", to = h.length) => h.slice(0, to).flatMap((p, i) => (p[key] === null ? [] : [{ x: x(p.at), y: y(p[key]!), gap: i > 0 && h[i - 1][key] === null }]));
  const both = h.filter((p) => p.high !== null && p.middle !== null), fan = both.length ? `${both.map((p, i) => `${i ? "L" : "M"}${x(p.at).toFixed(1)} ${y(Math.max(p.high!, p.middle!)).toFixed(1)}`).join("")}${[...both].reverse().map((p) => `L${x(p.at).toFixed(1)} ${y(p.middle!).toFixed(1)}`).join("")}Z` : "";
  const step = [50, 100, 200, 500].find((s) => (high - low) / s <= Math.max(2, height / (40 * unit))) ?? 1000, ticks = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
  const midnights = h.filter((p) => new Date(p.at - 3 * HOUR).getUTCHours() === 0).map((p) => p.at), some = Math.ceil((midnights.length * 52 * unit) / Math.max(1, width - pad.l - pad.r)), days = midnights.filter((_, i) => i % some === 0);
  const go = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(), t = start + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (end - start); onAt(Math.min(h.length - 1, Math.max(0, Math.round((t - start) / HOUR)))); };
  return (
    <div ref={box} className="flow past" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); go(e); }} onPointerMove={(e) => { if (e.buttons) go(e); }}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={tr(`Enchente de ${title} em ${place.name}: rio medido e previsão de 12 horas antes`, `Flood of ${title} in ${place.name}: the river as measured, and as forecast 12 hours before`)}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 12 * unit} y={y(t)} dy="0.35em" textAnchor="end">{metres(t, false)}</text></g>)}
          {days.map((d) => <g key={d} className="grid"><line x1={x(d)} x2={x(d)} y1={height - pad.b} y2={height - pad.b + 5 * unit} /><text x={x(d) + 6 * unit} y={height - 6 * unit}>{dayOf(d)}</text></g>)}
          <path className="fan" d={fan} /><path className="ghost" d={curve(dots("came"))} />
          <path className="told" d={curve(dots("middle"))} />
          <g className="limit flood"><line x1={pad.l} x2={width - pad.r} y1={y(place.flood)} y2={y(place.flood)} /><text x={pad.l + 6 * unit} y={y(place.flood) - 6 * unit}>{tr("Inundação", "Flood level")} {metres(place.flood, false)}</text></g>
        </svg>
      )}
      {width > 0 && height > 40 && <Reveal to={at === null ? width : x(h[at].at)} width={width} height={height}><River dots={dots("came")} bottom={height - pad.b} width={width} flood={y(place.flood)} unit={unit} /></Reveal>}
      {width > 0 && height > 40 && (
        <svg width={width} height={height} aria-hidden>
          {moments.filter((m) => m.at !== null && m.cm !== null && (at === null || m.i <= at)).map((m) => <circle key={`${m.i}${m.kind}`} className={`moment ${m.kind}`} cx={x(h[m.i].at)} cy={y(m.cm!)} r={2.2 * unit} />)}
        </svg>
      )}
      {at !== null && width > 0 && height > 40 && <Cursor x={x(h[at].at)} y={h[at].came === null ? null : y(h[at].came)} top={pad.t} bottom={height - pad.b} />}
    </div>
  );
}

/** What happened, and when: each line is a way into the film, and lights up as the film goes past it. */
function Tale({ moments, at, onHour }: { moments: Moment[]; at: number | null; onHour: (hour: number) => void }) {
  const { t, dayOf, hourOf, metres } = useSay(), now = at === null ? -1 : moments.findLastIndex((m) => m.i <= at);
  return (
    <div className={`tale ${at === null ? "whole" : ""}`} style={{ "--rows": moments.length } as React.CSSProperties}>
      {moments.map((m, n) => <button key={`${m.i}${m.kind}${m.at}`} type="button" className={`${m.kind} ${n < now ? "gone" : n === now ? "on" : ""}`} onClick={() => onHour(m.i)}><time>{m.at === null ? t("depois", "later") : <>{dayOf(m.at)}<b>{hourOf(m.at)}</b></>}</time><i /><span>{m.text}</span><em>{m.cm === null ? "" : metres(m.cm)}</em></button>)}
    </div>
  );
}
/** Where the flood stands among the others of the same gauge. */
function Ranks({ place, flood, onFlood }: { place: Place; flood: Flood; onFlood: (f: Flood) => void }) {
  const { metres, monthOf } = useSay(), all = [...place.floods].sort((a, b) => b.peak - a.peak), at = all.findIndex((f) => f.start === flood.start), from = Math.max(0, Math.min(at - 2, all.length - 5)), shown = all.slice(from, from + 5), most = Math.max(1, all[0].peak - place.flood);
  return (
    <div className="levels ranks" style={{ "--rows": shown.length } as React.CSSProperties}>
      {shown.map((f) => <button key={f.start} type="button" className={f.start === flood.start ? "on" : ""} onClick={() => onFlood(f)}><span>{monthOf(f.top)}</span><div className="thread"><i style={{ width: `${((f.peak - place.flood) / most) * 100}%` }} /></div><em>{metres(f.peak)}</em></button>)}
    </div>
  );
}

/** `at` is the hour of the film on screen; with none, the flood is told at its peak, which marks on the walls gave when the gauge had died. */
export function PastSide({ film, flood, place, at, towns, onHour, onFlood, onAll }: { film: Film | null; flood: Flood; place: Place; at: number | null; towns: Towns; onHour: (hour: number) => void; onFlood: (f: Flood) => void; /** Back to all the floods of the state. */ onAll: () => void }) {
  const s = useSay(), { t, count, dayOf, hourOf, metres, momentOf, nth, span, upTo } = s, names = namesOf(s);
  // With no hour chosen, the film stands at the highest that the gauge measured.
  const line = film ? river(film) : [], hour = film ? (at ?? topOf(film)) : 0, seen = film ? lastSeen(film, hour) : null, came = line[hour] ?? null, when = film ? film.begins + hour * HOUR : flood.top;
  const mute = at !== null && film !== null && came === null, cm = at === null ? flood.peak : (seen?.cm ?? null), step = cm === null ? null : stepAt(place, cm), high = film?.high?.[hour] ?? null, middle = film?.middle?.[hour] ?? null, clock = `${dayOf(when)}, ${hourOf(when)}`;
  const rank = [...place.floods].sort((a, b) => b.peak - a.peak).findIndex((f) => f.start === flood.start) + 1, going = film !== null && !film.ended, told = Boolean(film?.high?.some((h) => h !== null)), warned = WARNINGS.filter((key) => place.scores[key] && flood[key] !== null);
  // Judged only while the river was over its flood level and the gauge alive.
  const judged = film?.middle && film.high ? film.came.flatMap((c, i) => (c !== null && c >= place.flood && film.middle![i] !== null && film.high![i] !== null ? [{ miss: Math.abs(c - film.middle![i]!), under: c <= Math.max(film.high![i]!, film.middle![i]!) }] : [])) : [], wrong = judged.length ? { hours: judged.length, mean: judged.reduce((a, b) => a + b.miss, 0) / judged.length, under: judged.filter((j) => j.under).length } : null;
  const moments = useMemo(() => (film ? momentsOf(s, film, flood, place, told ? 8 : 14) : []), [s, film, flood, place, told]), heard = film && seen ? Math.round((seen.at - film.begins) / HOUR) : hour, day: Hour[] = film ? river(film).slice(Math.max(0, heard - 25), heard + 1).flatMap((c, i) => (c === null ? [] : [[film.begins + (Math.max(0, heard - 25) + i) * HOUR, c] as Hour])) : [];
  const own = place.floods.findIndex((f) => f.start === flood.start), before = place.floods[own - 1], after = place.floods[own + 1];
  return (
    <>
      <Who place={place} towns={towns} onClose={onAll} turn={{ back: before ? () => onFlood(before) : null, next: after ? () => onFlood(after) : null }} line={at !== null ? momentOf(when) : `${going ? t("Pico até agora", "Peak so far") : t("Pico", "Peak")} ${t("em", flood.timed ? "on" : "in")} ${dayOfTop(s, flood)}`}><button type="button" className="quiet" onClick={onAll}><Icon name="back" />{t("Todas as enchentes", "All floods")}</button></Who>
      <Scroll>
        <div className={`cards town past-of ${told || warned.length ? "" : "untold"}`}>
          <Ruler place={place} cm={cm} name={at === null ? t("Pico", "Peak") : mute ? t("Última leitura", "Last reading") : t("Nesta hora", "This hour")} mute={mute} />
          <Card title={going ? t("Enchente em andamento", "Flood under way") : t("Pico desta enchente", "Peak of this flood")}><dl><Fact label={place.floods.length === 1 ? t("A única no registro", "The only one on record") : rank === 1 ? t(`A maior das ${place.floods.length} no registro`, `The greatest of the ${place.floods.length} on record`) : t(`${nth(rank)} maior das ${place.floods.length} no registro`, `${nth(rank)} greatest of the ${place.floods.length} on record`)} big>{metres(flood.peak)}</Fact>{place.floods.length > 1 && <Way part={(flood.peak - place.flood) / (Math.max(...place.floods.map((f) => f.peak)) - place.flood)} told={t("Da inundação à maior daqui", "From the flood level to the greatest here")} end={metres(Math.max(...place.floods.map((f) => f.peak)))} />}<div className="pair"><Fact label={t("Acima da inundação", "Above flood level")}>{metres(flood.peak - place.flood)}</Fact>{flood.timed && flood.top > flood.start && <Fact label={t("Da inundação ao pico", "Flood level to peak")}>{long(s, (flood.top - flood.start) / HOUR)}</Fact>}{flood.speed !== null && flood.speed > 0 && <Fact label={t("Subiu até", "Rose by up to")}>{metres(flood.speed)} {t("por hora", "an hour")}</Fact>}</div></dl></Card>
          <Card title={at === null ? t("O que a régua mediu", "What the gauge measured") : t("Rio nesta hora", "River at this hour")} note={film ? clock : undefined}>{film && <><dl>
            <Fact label={mute ? (seen ? `${t("Parou de enviar às", "Stopped sending at")} ${hourOf(seen.at)}` : t("Ainda não enviava leitura", "Not sending readings yet")) : came! >= place.flood ? `${metres(came! - place.flood)} ${t("acima da inundação", "above the flood level")}` : when < flood.start ? `${span((flood.start - when) / HOUR)} ${t("até inundar", "until it floods")}` : t("Abaixo da inundação", "Below the flood level")} big>{mute ? t("régua muda", "silent gauge") : metres(came!)}</Fact>
            {mute && seen && <Fact label={t("Última leitura", "Last reading")}>{metres(seen.cm)}</Fact>}
          </dl>{day.length > 2 && <Pace hours={day} />}</>}</Card>
          {told && <Card title={t("Previsto 12 horas antes", "Forecast 12 hours before")} note={clock}><dl><Fact label={high === null ? t("Não havia previsão para esta hora", "There was no forecast for this hour") : t("Podia chegar a", "Could have reached")} big>{high === null ? "—" : metres(Math.max(high, middle ?? 0))}</Fact>
            <div className="pair four"><Fact label={t("Provável", "Likely")}>{middle === null ? "—" : metres(middle)}</Fact><Fact label={t("Veio", "What came")}>{came === null ? t("régua muda", "silent gauge") : metres(came)}</Fact><Fact label={t("Erro médio nesta cheia", "Mean error in this flood")}>{wrong ? metres(wrong.mean) : "—"}</Fact><Fact label={t("Ficou dentro do previsto", "Within the forecast")}>{wrong ? `${Math.round((wrong.under / wrong.hours) * 100)}% ${t("das horas", "of the hours")}` : "—"}</Fact></div></dl></Card>}
          <Card title={mute ? t("Casas alcançadas na última leitura", "Homes reached at the last reading") : at !== null ? t("Casas alcançadas nesta hora", "Homes reached at this hour") : t("Casas alcançadas no pico", "Homes reached at the peak")}><dl><Fact label={step?.homeHigh ? `${isRelief(place) ? t("Censo 2022, na água estimada", "2022 Census, on estimated water") : `${t("Mais provável", "Most likely")}: ${count(step.home)}`}${mute ? t(". Pode ter subido mais", ". It may have risen further") : ""}` : t("Nenhuma neste nível", "None at this level")} big>{step?.homeHigh ? upTo(count(step.homeHigh)) : mute ? t("não dá para saber", "no way to know") : t("nenhuma", "none")}</Fact><Others place={place} cm={cm} /></dl></Card>
          {warned.length > 0 && <Card title={t("Antecedência de cada aviso", "How early each warning came")}><div className="early">{warned.map((key) => <div key={key} className={key}><span>{names[key]}</span><em>{flood[key] === 0 ? t("não avisou antes", "no warning before") : `${span(flood[key]!)} ${t("antes", "before")}`}</em><div className="thread">{flood[key]! > 0 && <i style={{ width: `${Math.min(100, (flood[key]! / Math.max(12, ...warned.map((k) => flood[k]!))) * 100)}%` }} />}</div></div>)}</div></Card>}
          <Card title={t(`Enchentes de ${place.name}`, `Floods in ${place.name}`)} note={`${nth(rank)} ${t("de", "of")} ${place.floods.length}`} wide={told && !warned.length}><Ranks place={place} flood={flood} onFlood={onFlood} /></Card>
          <Card title={t("Linha do tempo", "Timeline")} note={film ? `${long(s, film.came.length - 1)}${t(" de filme", ", hour by hour")}` : undefined} wide>{film && <Tale moments={moments} at={at} onHour={onHour} />}</Card>
        </div>
      </Scroll>
    </>
  );
}
const WARNINGS = ["observation", "attention", "alarm"] as const;
