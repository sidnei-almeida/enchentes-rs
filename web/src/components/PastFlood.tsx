"use client";

import { count, dateOf, dayOf, hourOf, metres, momentOf, span } from "@/lib/format";
import { isRelief, stepAt } from "@/lib/risk";
import type { Film, Flood, Place } from "@/lib/types";
import { curve, River } from "./chart";
import { Ruler } from "./Ruler";
import { Card, Fact, Scroll, useSize } from "./ui";
import { Who, type Towns } from "./Who";

const HOUR = 3_600_000, MONTH = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "America/Sao_Paulo" });
export const monthOf = (f: Flood) => MONTH.format(f.top);
const startOf = (film: Film) => Date.parse(film.from);
/** The film of a flood: towns that share a gauge share it. */
export const filmOf = (films: Film[], places: Place[], place: Place, flood: Flood) => films.find((f) => places.find((p) => p.slug === f.slug)?.gauge === place.gauge && Math.abs(Date.parse(`${f.flood.replace(" ", "T")}-03:00`) - flood.start) < 40 * HOUR) ?? null;
/** What the gauge said last, up to an hour of the film. A gauge that died in the flood must not look like a dry street. */
export function lastSeen(film: Film, at: number): { cm: number; at: number } | null { for (let i = Math.min(at, film.came.length - 1); i >= 0; i--) if (film.came[i] !== null) return { cm: film.came[i]!, at: startOf(film) + i * HOUR }; return null; }
/** The hour of the film when the river was highest. */
export const topOf = (film: Film) => film.came.reduce((best: number, v, i) => (v !== null && v > (film.came[best] ?? -1e9) ? i : best), 0);
export const isGreat = (f: Flood) => Math.abs(f.start - Date.parse("2024-05-01T00:00:00-03:00")) < 72 * HOUR;

/** Every flood on record at a gauge, as high as it went over the flood level. */
export function Record({ place, chosen, hasFilm, onChoose }: { place: Place; chosen: Flood; hasFilm: (f: Flood) => boolean; onChoose: (f: Flood) => void }) {
  const most = Math.max(...place.floods.map((f) => f.peak - place.flood), 100), year = (f: Flood) => new Date(f.top - 3 * HOUR).getUTCFullYear(), gap = Math.ceil(place.floods.length / 9);
  // A year is written under its first flood, unless the one before it is too close.
  const written = place.floods.reduce((all: number[], f, i) => ((i === 0 || year(f) !== year(place.floods[i - 1])) && (!all.length || i - all.at(-1)! >= gap) ? [...all, i] : all), []);
  return (
    <div className="ages" role="group" aria-label={`Enchentes no registro de ${place.name}`}>
      {place.floods.map((f, i) => (
        <button key={f.start} type="button" className={hasFilm(f) ? "film" : ""} aria-pressed={f.start === chosen.start} aria-label={`${dateOf(f.top)}, pico de ${metres(f.peak)}`} onClick={() => onChoose(f)}>
          <i style={{ height: `${Math.max(4, ((f.peak - place.flood) / most) * 100)}%` }} />
          <small>{written.includes(i) ? year(f) : ""}</small>
          <span className="tip">{dateOf(f.top)}<b>{metres(f.peak)}</b></span>
        </button>
      ))}
    </div>
  );
}

/** The river as it came, up to the hour on screen, and what had been forecast twelve hours before for each hour. */
export function PastChart({ film, place, at, title, onAt }: { film: Film; place: Place; /** With none the whole flood is drawn. */ at: number | null; title: string; onAt: (i: number) => void }) {
  const [box, { width, height, unit }] = useSize<HTMLDivElement>(), start = startOf(film), h = film.came.map((came, i) => ({ at: start + i * HOUR, came, middle: film.middle[i], high: film.high[i] })), end = h.at(-1)!.at;
  const all = h.flatMap((p) => [p.came, p.high]).filter((v) => v !== null), low = Math.max(0, Math.min(...all) - 40), high = Math.max(...all, place.flood) + 80;
  const pad = { l: 52 * unit, r: 16 * unit, t: 16 * unit, b: 24 * unit }, x = (t: number) => pad.l + ((t - start) / (end - start)) * (width - pad.l - pad.r), y = (v: number) => pad.t + (1 - (v - low) / (high - low)) * (height - pad.t - pad.b);
  const dots = (key: "came" | "middle" | "high", to = h.length) => h.slice(0, to).flatMap((p, i) => (p[key] === null ? [] : [{ x: x(p.at), y: y(p[key]!), gap: i > 0 && h[i - 1][key] === null }]));
  const both = h.filter((p) => p.high !== null && p.middle !== null), fan = both.length ? `${both.map((p, i) => `${i ? "L" : "M"}${x(p.at).toFixed(1)} ${y(Math.max(p.high!, p.middle!)).toFixed(1)}`).join("")}${[...both].reverse().map((p) => `L${x(p.at).toFixed(1)} ${y(p.middle!).toFixed(1)}`).join("")}Z` : "";
  const step = [50, 100, 200, 500].find((s) => (high - low) / s <= Math.max(2, height / (40 * unit))) ?? 1000, ticks = Array.from({ length: Math.floor(high / step) - Math.ceil(low / step) + 1 }, (_, i) => (Math.ceil(low / step) + i) * step);
  const days = h.filter((p) => new Date(p.at - 3 * HOUR).getUTCHours() === 0).map((p) => p.at);
  const go = (e: React.PointerEvent) => { const r = box.current!.getBoundingClientRect(), t = start + ((e.clientX - r.left - pad.l) / (width - pad.l - pad.r)) * (end - start); onAt(Math.min(h.length - 1, Math.max(0, Math.round((t - start) / HOUR)))); };
  return (
    <div ref={box} className="flow past" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); go(e); }} onPointerMove={(e) => { if (e.buttons) go(e); }}>
      {width > 0 && height > 40 && (
        <svg width={width} height={height} role="img" aria-label={`Enchente de ${title} em ${place.name}: rio medido e previsão de 12 horas antes`}>
          {ticks.map((t) => <g key={t} className="grid"><line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} /><text x={pad.l - 12 * unit} y={y(t)} dy="0.35em" textAnchor="end">{metres(t, false)}</text></g>)}
          {days.map((d) => <g key={d} className="grid"><line x1={x(d)} x2={x(d)} y1={height - pad.b} y2={height - pad.b + 5 * unit} /><text x={x(d) + 6 * unit} y={height - 6 * unit}>{dayOf(d)}</text></g>)}
          <path className="fan" d={fan} /><path className="ghost" d={curve(dots("came"))} />
          {dots("came", at === null ? h.length : at + 1).length > 0 && <River dots={dots("came", at === null ? h.length : at + 1)} bottom={height - pad.b} width={width} flood={y(place.flood)} unit={unit} />}
          <path className="told" d={curve(dots("middle"))} />
          <g className="limit flood"><line x1={pad.l} x2={width - pad.r} y1={y(place.flood)} y2={y(place.flood)} /><text x={pad.l + 6 * unit} y={y(place.flood) - 6 * unit}>Inundação {metres(place.flood, false)}</text></g>
          {at !== null && <g className="cross"><line x1={x(h[at].at)} x2={x(h[at].at)} y1={pad.t} y2={height - pad.b} />{h[at].came !== null && <circle cx={x(h[at].at)} cy={y(h[at].came!)} r={4.5 * unit} />}</g>}
        </svg>
      )}
    </div>
  );
}

/** `at` is the hour of the film on screen; with none, the flood is told at its peak, which marks on the walls gave when the gauge had died. */
export function PastSide({ film, flood, place, at, towns }: { film: Film | null; flood: Flood; place: Place; at: number | null; towns: Towns }) {
  // With no hour chosen, the film stands at the highest that the gauge measured.
  const things = isRelief(place) ? "Construções alcançadas" : "Casas alcançadas", hour = film ? (at ?? topOf(film)) : 0, seen = film ? lastSeen(film, hour) : null, came = film ? film.came[hour] : null, when = film ? startOf(film) + hour * HOUR : flood.top, mute = at !== null && film !== null && came === null, cm = at === null ? flood.peak : (seen?.cm ?? null), step = cm === null ? null : stepAt(place, cm);
  const high = film?.high[hour] ?? null, middle = film?.middle[hour] ?? null, rank = [...place.floods].sort((a, b) => b.peak - a.peak).findIndex((f) => f.start === flood.start) + 1, clock = `${dayOf(when)}, ${hourOf(when)}`;
  const said: [string, "observation" | "attention" | "alarm"][] = [["Observação", "observation"], ["Atenção", "attention"], ["Alarme", "alarm"]];
  return (
    <>
      <Who place={place} towns={towns} line={at !== null ? momentOf(when) : `Pico em ${dateOf(flood.top)}`} />
      <Scroll>
        <div className="cards town">
          <Ruler place={place} cm={cm} name={at === null ? "Pico" : mute ? "Última leitura" : "Nesta hora"} mute={mute} />
          <Card title="Pico desta enchente"><dl><Fact label={rank === 1 ? `A maior das ${place.floods.length} no registro` : `${rank}ª maior das ${place.floods.length} no registro`} big>{metres(flood.peak)}</Fact><Fact label="Acima do nível de inundação">{metres(flood.peak - place.flood)}</Fact></dl></Card>
          <Card title={at === null ? "O que a régua mediu" : "Rio nesta hora"} note={film ? clock : undefined}>{!film ? <p className="hint">Desta enchente há só o pico, sem as horas.</p> : <dl>
            <Fact label={mute ? (seen ? `Parou de enviar às ${hourOf(seen.at)}` : "Ainda não enviava leitura") : came! >= place.flood ? `${metres(came! - place.flood)} acima da inundação` : when < flood.start ? `${span((flood.start - when) / HOUR)} até inundar` : "Abaixo da inundação"} big>{mute ? "régua muda" : metres(came!)}</Fact>
            {mute && seen && <Fact label="Última leitura">{metres(seen.cm)}</Fact>}
            {at === null && flood.peak - came! > 30 && <p className="hint">A régua parou antes do pico. Ele foi medido depois, pelas marcas da água.</p>}
          </dl>}</Card>
          <Card title="Previsto 12 horas antes" note={film ? clock : undefined}>{!film || high === null ? <p className="hint">{film ? "Não havia previsão para esta hora." : "Não há previsão hora a hora desta enchente."}</p> : <dl><Fact label="Podia chegar a" big>{metres(Math.max(high, middle ?? 0))}</Fact>{middle !== null && <Fact label="Provável">{metres(middle)}</Fact>}</dl>}</Card>
          <Card title={mute ? `${things} na última leitura` : at !== null ? `${things} nesta hora` : `${things} no pico`}><dl><Fact label={step?.homeHigh ? `${isRelief(place) ? "Estimadas pelo relevo" : `Mais provável: ${count(step.home)}`}${mute ? ". Pode ter subido mais" : ""}` : "Nenhuma no nível desta hora"} big>{step?.homeHigh ? `até ${count(step.homeHigh)}` : mute ? "não dá para saber" : "nenhuma"}</Fact>{step?.homeHigh ? <div className="pair"><Fact label="Escolas">{step.schoolHigh ? `até ${count(step.schoolHigh)}` : "nenhuma"}</Fact><Fact label="Unidades de saúde">{step.healthHigh ? `até ${count(step.healthHigh)}` : "nenhuma"}</Fact></div> : null}</dl></Card>
          <Card title="Antecedência de cada aviso">{new Date(flood.start).getFullYear() < 2021 ? <p className="hint">Os avisos foram testados nas enchentes a partir de 2021.</p> : <table className="record"><tbody>{said.map(([name, key]) => <tr key={key}><th scope="row"><i className={key} />{name}</th><td>{flood[key] === null ? (place.scores[key] ? "não a tempo" : "não existe aqui") : span(flood[key]!)}</td></tr>)}</tbody></table>}</Card>
          <Card title="Como ler"><p className="hint">{film ? "Aperte Assistir, no mapa, para ver hora a hora, ou arraste no gráfico. Cada ano foi previsto só com o que o modelo aprendeu nos anos anteriores." : "Desta enchente há o pico, sem a previsão hora a hora."}</p></Card>
        </div>
      </Scroll>
    </>
  );
}
