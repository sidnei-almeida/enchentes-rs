"use client";

import { proofOf, SAID } from "@/lib/proof";
import { ago, count, dayOf, decimal, hourOf, metres, rate, span, speedOf } from "@/lib/format";
import { alsoAt, drawnOf, gradeOf, homesAt, hoursOf, isFresh, isSpeaking, isRelief, isStudied, meansOf, mostOf, NAMES, seenBy, seenOf, silence, sinceOf, speaks, stepAt } from "@/lib/risk";
import type { Flood, Gauge, Place, Warning } from "@/lib/types";
import { Icon } from "./Icon";
import { Badge } from "./Mark";
import { Pace } from "./Pace";
import { Ruler } from "./Ruler";
import { Others, Spots } from "./Spots";
import { Card, Fact, Scroll } from "./ui";
import { Who, type Towns } from "./Who";

const HOUR = 3_600_000;
const some = (n: number | undefined) => (n ? `até ${count(n)}` : "nenhuma");

/** What the water reaches at some levels, side by side. */
function Reach({ place, levels }: { place: Place; levels: { title: string; cm: number | null }[] }) {
  const row = (name: string, of: (cm: number) => number) => <tr><th scope="row">{name}</th>{levels.map(({ cm }, i) => { const n = cm === null ? 0 : of(cm); return <td key={i} className={n ? "over" : ""}>{cm === null ? "—" : some(n)}</td>; })}</tr>;
  return (
    <table className="record reach">
      <thead><tr><th scope="col" />{levels.map((l) => <th key={l.title} scope="col">{l.title}</th>)}</tr></thead>
      <tbody>{row("Casas", (cm) => homesAt(place, cm))}{row("Escolas", (cm) => alsoAt(place, cm)?.school ?? 0)}{row("Saúde", (cm) => alsoAt(place, cm)?.health ?? 0)}{row("Polícia, bombeiros", (cm) => alsoAt(place, cm)?.safety ?? 0)}{row("Empresas", (cm) => alsoAt(place, cm)?.firm ?? 0)}</tbody>
    </table>
  );
}

/** How each warning did here: a point for each flood, and the three numbers that say how much it can be trusted. */
function Record({ place, only }: { place: Place; only?: Warning }) {
  const own = SAID.filter((w) => place.scores[w]);
  if (!own.length) return <p className="hint">Os avisos daqui ainda não foram testados em enchentes passadas.</p>;
  return (
    <>
      <div className="trust">{own.map((w) => { const s = proofOf(place, w)!; return (
        <section key={w} className={`${w} ${only === w ? "on" : ""}`}>
          <h4>{NAMES[w]}<span className="points" aria-hidden>{Array.from({ length: s.floods }, (_, i) => <u key={i} className={i < s.warned ? "hit" : ""} />)}</span></h4>
          <dl><div><dt>avisadas</dt><dd>{s.warned} de {s.floods}</dd></div><div><dt>antes</dt><dd>{s.hours === null ? "sem conta" : `${count(s.hours)} h`}</dd></div><div><dt>falsos por ano</dt><dd>{decimal(s.falsePerYear)}</dd></div></dl>
        </section>
      ); })}</div>
      <p className="hint">Cada ponto é uma enchente. Cheio, foi avisada com 3 horas ou mais.</p>
    </>
  );
}

/** The gauges that the forecast reads, and when they are few, others near by that a person may want to look at too. */
function Feeds({ place, gauges, now }: { place: Place; gauges: Gauge[]; now: number }) {
  const feeds = place.feeds.flatMap((code) => gauges.find((g) => g.code === code) ?? []).slice(0, 8), far = (g: Gauge) => Math.hypot((g.lon - place.lon) * 0.87, g.lat - place.lat);
  const near = feeds.length > 4 ? [] : gauges.filter((g) => g.code !== place.gauge && g.name !== place.name && !feeds.includes(g) && isSpeaking(g, now)).sort((a, b) => far(a) - far(b)).slice(0, 6 - feeds.length);
  const row = (g: Gauge) => <div key={g.code}><span>{g.name}</span><em>{g.last && isSpeaking(g, now) ? metres(g.last[1]) : "sem leitura"}</em><em>{g.speed === null || !isSpeaking(g, now) ? "—" : rate(g.speed)}</em></div>;
  return (
    <div className="feeds" style={{ "--rows": feeds.length + near.length + 1 + (near.length ? 1 : 0) } as React.CSSProperties}>
      <p><span>{feeds.length ? "" : "Nenhuma: a previsão usa a própria régua e a chuva"}</span><em>nível</em><em>últimas 3 h</em></p>
      {feeds.map(row)}{near.length > 0 && <p><span>Por perto, só para olhar</span></p>}{near.map(row)}
    </div>
  );
}

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "America/Sao_Paulo" });
/** The floods on record that a card has room for, each one as high as it went over the flood level. */
const Floods = ({ floods, place }: { floods: Flood[]; place: Place }) => {
  const most = Math.max(...place.floods.map((f) => f.peak - place.flood), 1);
  return <div className="greats" style={{ "--rows": floods.length } as React.CSSProperties}>{floods.map((f) => <div key={f.start}><span>{MONTH.format(f.top)}</span><div className="thread"><i style={{ width: `${Math.max(1, ((f.peak - place.flood) / most) * 100)}%` }} /></div><em>{metres(f.peak)}</em></div>)}</div>;
};

export function Now({ place, gauges, now, towns, radar, onRadar, onClose }: { place: Place; gauges: Gauge[]; now: number; towns: Towns; /** The map is showing what the radar saw. */ radar: boolean; onRadar: () => void; onClose: () => void }) {
  const next = place.forecast?.ahead ?? [], grade = gradeOf(place, now), last = place.hours.at(-1), f = place.forecast, most = mostOf(place), fresh = isFresh(place, now), on = speaks(place, now), before = last && place.hours.findLast(([at]) => at <= last[0] - 3 * HOUR);
  const speed = last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null, over = last && fresh ? last[1] >= place.flood : false, great = [...place.floods].sort((a, b) => b.peak - a.peak);
  // The hours of the forecast count from when it was made, and the reader counts from now.
  const left = (h: number) => { const n = Math.round((f!.hour + h * HOUR - now) / HOUR); return n < 1 ? "menos de 1 h" : `${n} h`; };
  return (
    <>
      <Who place={place} towns={towns} onClose={onClose} line={grade === "blind" ? silence(place, now) : `${meansOf(place, grade)} ${sinceOf(place, now)}`.trim()}><Badge grade={grade} /></Who>
      <Scroll>
        <div className="cards town">
          <Ruler place={place} cm={last?.[1] ?? null} name={on ? "Agora" : "Última leitura"} mute={!on} ahead={f ? [Math.min(...next.map((a) => a.cm)), most!] : null} />
          <Card title={on ? "Rio agora" : "Rio na última leitura"}>
            <dl><Fact label={last ? `Leitura ${ago(now - last[0])}` : "A régua não está enviando leitura"} big note={speed === null || !fresh ? undefined : on ? speedOf(speed) : `${speedOf(speed)}, na leitura`}>{last ? metres(last[1]) : "sem leitura"}</Fact></dl>
            <Pace hours={place.hours} />
            <dl className="foot">
              <div className="pair">
                {last && fresh && <Fact label={over ? "Acima da inundação" : "Falta para inundar"}>{metres(Math.abs(place.flood - last[1]))}</Fact>}
                <Fact label="Inunda em">{metres(place.flood)}</Fact>
                {place.rain24 !== null && <Fact label="Chuva em 24 h">{decimal(place.rain24)} mm</Fact>}
              </div>
            </dl>
            {place.pass && <button type="button" className="sky" aria-pressed={radar} onClick={onRadar}><span>Radar do satélite, {dayOf(place.pass.at)} às {hourOf(place.pass.at)}</span><em>{seenBy(place.pass, place.flood)}</em></button>}
            {place.source === "PRESS" && <p className="hint">Nível de inundação publicado pela imprensa, sem documento oficial encontrado.</p>}
          </Card>
          <Card title={`Próximas ${hoursOf(place)} horas`} note={f ? `feita ${ago(now - f.made)}` : undefined}>
            {f ? <><dl><Fact label="Pode chegar a" big>{metres(most!)}</Fact></dl>
              <table className="record"><thead><tr><th scope="col">Daqui a</th><th scope="col">Provável</th><th scope="col">Pode chegar a</th></tr></thead><tbody>{next.map((a) => <tr key={a.h}><th scope="row">{left(a.h)}<small>{hourOf(f.hour + a.h * HOUR)}</small></th><td className={a.cm >= place.flood ? "over" : ""}>{metres(a.cm)}</td><td className={a.high >= place.flood ? "over" : ""}>{metres(a.high)}</td></tr>)}</tbody></table>
              {hoursOf(place) > 12 && <p className="hint">Em cheia, o rio passou do “pode chegar a” em cerca de 2 de cada 10 vezes.</p>}</> : <p className="hint">Não há previsão para este lugar agora.</p>}
          </Card>
          <Card title="Ao alcance da água">
            {isStudied(place) ? <><Reach place={place} levels={[{ title: on ? "Agora" : "Na última leitura", cm: last && fresh ? last[1] : null }, { title: most === null ? "Na previsão" : `Se chegar a ${metres(most, false).replace(" ", "\u00a0")}`, cm: most }, ...(great.length ? [{ title: `Na maior, ${metres(great[0].peak, false).replace(" ", "\u00a0")}`, cm: great[0].peak }] : [])]} /><p className="hint">{isRelief(place) ? "Endereços do Censo 2022 na água estimada pelo relevo." : "Mostro o número mais alto: o provável é menor."}</p></> : <p className="hint">Ainda não há estudo de onde a água chega aqui.</p>}
          </Card>
          <Card title="Maiores enchentes aqui" note={place.floods.length ? `${place.floods.length} desde ${new Date(place.floods[0].start).getFullYear()}` : undefined}>{great.length ? <Floods floods={great.slice(0, 6)} place={place} /> : <p className="hint">Nenhuma enchente no registro desta régua.</p>}</Card>
          <Card title="Quanto cada aviso acerta aqui"><Record place={place} only={f?.warning} /></Card>
          <Card title="Réguas que ajudam a prever">
            <Feeds place={place} gauges={gauges} now={now} />
          </Card>
        </div>
      </Scroll>
    </>
  );
}

/** Where the water on the map comes from, and whether anybody checked it in this town. */
const studied = (place: Place) => drawnOf(place)?.guess
  ? "As casas e as ruas vêm do estudo oficial do Serviço Geológico do Brasil, que só cobre esta margem. No mapa, para as duas margens valerem o mesmo, a água é a que os satélites viram em maio de 2024, preenchida pela altura do terreno."
  : "Do mapa oficial de alagamento do Serviço Geológico do Brasil, feito nível por nível. Longe da cidade ele acaba, e dali em diante a água segue pela altura do terreno até voltar ao leito.";
function source(place: Place): string {
  const seen = seenOf(place), known = isRelief(place) || place.steps[0]?.source === "countryside";
  if (!known) return "Aqui não existe mapa oficial de alagamento por nível. A água é uma estimativa: o que os satélites viram em maio de 2024, preenchido pelo relevo. Por isso não digo quais ruas alagam.";
  const checked = seen.above ? `corrigida com ${seen.above} cheias vistas por satélite nesta cidade${seen.may ? " e conferida com os satélites de maio de 2024" : ""}` : seen.may ? "conferida com os satélites de maio de 2024" : null;
  return `Aqui não existe estudo oficial de onde a água chega. O mapa é uma estimativa pela altura do terreno${checked ? `, ${checked}` : ". Ainda não há imagem de satélite de uma cheia daqui que sirva para conferir"}. Serve para ter ideia do tamanho, não para dizer se uma casa alaga.`;
}

/** How far along something is, on a line that ends somewhere known. */
export const Way = ({ part, told, end }: { part: number; told: string; end: string }) => <div className="share"><div className="thread"><i style={{ width: `${Math.min(100, Math.max(0, part * 100))}%` }} /></div><p><span>{told}</span><em>{end}</em></p></div>;
/** How much of all that the highest water of the study reaches is already wet. */
export const Share = ({ part, whole, told }: { part: number; whole: number; told: string }) => whole > 0 && <div className="share"><div className="thread"><i style={{ width: `${Math.min(100, (part / whole) * 100)}%` }} /></div><p><span>{part / whole < 0.01 && part ? "menos de 1" : Math.round((part / whole) * 100)}% {told}</span><em>{count(whole)}</em></p></div>;

/** Metre by metre, what gets wet: a click takes the river there. */
function Levels({ place, cm, onMove }: { place: Place; cm: number; onMove: (cm: number) => void }) {
  const first = place.steps[0].level, last = place.steps.at(-1)!.level, by = Math.max(50, Math.ceil((last - place.flood) / 8 / 50) * 50), levels = Array.from({ length: 9 }, (_, i) => place.flood + i * by).filter((l) => l <= last && l >= first - by), most = Math.max(1, place.steps.at(-1)!.homeHigh);
  const on = levels.reduce((a, l) => (Math.abs(l - cm) < Math.abs(a - cm) ? l : a), levels[0]), said = (n: number | undefined) => (n ? `até ${count(n)}` : "—");
  return (
    <div className="levels short" style={{ "--rows": levels.length + 1 } as React.CSSProperties}>
      <p><span>nível</span><em /><em>casas</em><em>já chegaram</em></p>
      {levels.map((l) => { const s = stepAt(place, l), floods = place.floods.filter((f) => f.peak >= l).length; return (
        <button key={l} type="button" className={Math.abs(on - cm) <= by / 2 && l === on ? "on" : ""} onClick={() => onMove(l)}>
          <span>{metres(l, false)}</span><div className="thread">{s?.homeHigh ? <i style={{ width: `${(s.homeHigh / most) * 100}%` }} /> : null}</div><em className={s?.homeHigh ? "" : "no"}>{said(s?.homeHigh)}</em>
          <em className={floods ? "" : "no"}>{floods ? `${floods} ${floods === 1 ? "vez" : "vezes"}` : "nunca"}</em>
        </button>
      ); })}
    </div>
  );
}

const STREETS = 22;
export function Rise({ place, cm, towns, onMove, onNow, onClose }: { place: Place; cm: number; towns: Towns; onMove: (cm: number) => void; onNow: () => void; onClose: () => void }) {
  const step = stepAt(place, cm), over = cm >= place.flood, official = place.steps.some((s) => s.source === "outline"), near = place.streets.filter((s) => s.level <= cm).sort((a, b) => b.level - a.level || Number(b.main) - Number(a.main)), came = place.floods.filter((f) => f.peak >= cm).sort((a, b) => b.peak - a.peak), last = place.hours.at(-1), great = place.floods.length ? Math.max(...place.floods.map((f) => f.peak)) : null, seen = seenOf(place);
  return (
    <>
      <Who place={place} towns={towns} onClose={onClose} line="Arraste a régua ou o gráfico para subir o rio."><button type="button" className="quiet" onClick={onNow}>Nível de agora</button></Who>
      <Scroll>
        <div className="cards town rise">
          <Ruler place={place} cm={cm} name="Neste nível" onMove={onMove} />
          <Card title="Com o rio em"><dl><Fact label={cm === place.flood ? "É o nível de inundação" : over ? `${metres(cm - place.flood)} acima da inundação` : `${metres(place.flood - cm)} abaixo da inundação`} big>{metres(cm)}</Fact>
            {great !== null && great > place.flood && <Way part={(cm - place.flood) / (great - place.flood)} told="Da inundação à maior enchente" end={metres(great)} />}
            <div className="pair">
              {last && <Fact label={cm >= last[1] ? "Acima de agora" : "Abaixo de agora"}>{metres(Math.abs(cm - last[1]))}</Fact>}
              {great !== null && <Fact label={cm <= great ? "Falta para a maior enchente" : "Acima da maior enchente"}>{metres(Math.abs(great - cm))}</Fact>}
              {!isRelief(place) && over && step && step.hours !== null && <Fact label="Desde o nível de inundação">{span(step.hours)}{step.fastest! < step.hours && <small>na mais rápida, {span(step.fastest!)}</small>}</Fact>}
            </div></dl></Card>
          <Card title="Casas alcançadas"><dl><Fact label={isRelief(place) ? "Censo 2022, na água estimada pelo relevo" : step?.homeHigh ? `Mais provável: ${count(step.home)}` : `As primeiras, perto de ${metres(place.flood)}`} big>{step?.homeHigh ? `até ${count(step.homeHigh)}` : "nenhuma"}</Fact>
            <Share part={step?.homeHigh ?? 0} whole={place.steps.at(-1)?.homeHigh ?? 0} told={`do que a água alcança com ${metres(place.steps.at(-1)?.level ?? cm, false)}`} />
            <Others place={place} cm={cm} /></dl></Card>
          <Card title="Enchentes que chegaram aqui" note={`${came.length} de ${place.floods.length}`}>{came.length ? <Floods floods={came.slice(0, 7)} place={place} /> : <p className="hint">Nenhuma do registro chegou a este nível.</p>}</Card>
          <Card title="De onde vem esta água"><p className="hint">{official ? studied(place) : source(place)}</p>
            <dl className="foot"><div className="pair"><Fact label="Estudo oficial">{official ? "existe" : "não existe"}</Fact>{!official && (isRelief(place) ? <Fact label="Corrigida por satélite">{seen.above ? `${seen.above} cheias` : "não"}</Fact> : null)}<Fact label="Satélites de maio de 2024">{official || !isRelief(place) || seen.may ? "conferida" : "sem imagem"}</Fact></div></dl></Card>
          <Card title="Conforme o rio sobe" note="clique num nível"><Levels place={place} cm={cm} onMove={onMove} /></Card>
          <Card title="Locais principais" className="spots"><Spots place={place} cm={cm} /></Card>
          {official && <Card title="Ruas alcançadas" note={near.length > STREETS ? `${near.length}, das últimas às primeiras` : String(near.length)} className="streets">{near.length ? <ul>{near.slice(0, near.length > STREETS ? STREETS - 1 : STREETS).map((s) => <li key={`${s.name}${s.bridge}`}><span>{s.bridge ? `Acesso da ponte, ${s.name}` : s.name}</span><em>{metres(s.level, false)}</em></li>)}{near.length > STREETS && <li className="more">e mais {near.length - STREETS + 1}, já com água antes</li>}</ul> : <p className="hint">Nenhuma rua com nome é alcançada neste nível.</p>}</Card>}
        </div>
      </Scroll>
    </>
  );
}

/** The level that is being tried, over the map: it changes while the river is dragged or climbs by itself. */
export const Climb = ({ place, cm, playing, onPlay }: { place: Place; cm: number; playing: boolean; onPlay: () => void }) => (
  <div className="climb">
    <header><p><strong>{place.name}</strong> com o rio em</p><b>{metres(cm)}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : "Simular a subida"}</button></header>
  </div>
);
