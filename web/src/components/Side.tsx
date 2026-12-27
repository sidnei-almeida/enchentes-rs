"use client";

import { ago, count, decimal, metres, rate, span, speedOf } from "@/lib/format";
import { drawnOf, gradeOf, hoursOf, isFresh, isSpeaking, isRelief, isStudied, meansOf, mostOf, NAMES, seenOf, silence, stepAt } from "@/lib/risk";
import type { Flood, Gauge, Place, Warning } from "@/lib/types";
import { Icon } from "./Icon";
import { Badge } from "./Mark";
import { Ruler } from "./Ruler";
import { Card, Fact, Scroll } from "./ui";
import { Who, type Towns } from "./Who";

const HOUR = 3_600_000;
const Things = (p: Place) => (isRelief(p) ? "Construções" : "Casas");

/** What the water reaches at some levels, side by side. */
function Reach({ place, levels }: { place: Place; levels: { title: string; cm: number | null }[] }) {
  const steps = levels.map((l) => (l.cm === null ? undefined : stepAt(place, l.cm))), row = (name: string, key: "homeHigh" | "schoolHigh" | "healthHigh") => <tr><th scope="row">{name}</th>{steps.map((s, i) => <td key={i} className={s?.[key] ? "over" : ""}>{s === undefined ? "—" : s?.[key] ? `até ${count(s[key])}` : "nenhuma"}</td>)}</tr>;
  return (
    <table className="record">
      <thead><tr><th scope="col" />{levels.map((l) => <th key={l.title} scope="col">{l.title}</th>)}</tr></thead>
      <tbody>{row(Things(place), "homeHigh")}{row("Escolas", "schoolHigh")}{row("Saúde", "healthHigh")}</tbody>
    </table>
  );
}

const WARN: Exclude<Warning, "none">[] = ["alarm", "attention", "observation"];
function Record({ place, only }: { place: Place; only?: Warning }) {
  return (
    <table className="record">
      <thead><tr><th scope="col">Aviso</th><th scope="col">Avisadas</th><th scope="col">Antecedência</th><th scope="col">Falsos por ano</th></tr></thead>
      <tbody>{WARN.map((w) => { const s = place.scores[w]; return s && <tr key={w} className={only === w ? "on" : ""}><th scope="row"><i className={w} />{NAMES[w]}</th><td>{s.warned} de {s.floods}</td><td>{count(s.median)} h</td><td>{decimal(s.falsePerYear)}</td></tr>; })}</tbody>
    </table>
  );
}

const MONTH = new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "America/Sao_Paulo" });
/** The floods on record that a card has room for. */
const Floods = ({ floods }: { floods: Flood[] }) => <table className="record"><tbody>{floods.map((f) => <tr key={f.start}><th scope="row">{MONTH.format(f.top)}</th><td>{metres(f.peak)}</td></tr>)}</tbody></table>;

export function Now({ place, gauges, now, towns }: { place: Place; gauges: Gauge[]; now: number; towns: Towns }) {
  const feeds = place.feeds.flatMap((code) => gauges.find((g) => g.code === code) ?? []), next = place.forecast?.ahead ?? [], grade = gradeOf(place, now), last = place.hours.at(-1), f = place.forecast, most = mostOf(place), fresh = isFresh(place, now), before = last && place.hours.findLast(([at]) => at <= last[0] - 3 * HOUR);
  const speed = last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null, over = last && fresh ? last[1] >= place.flood : false, great = [...place.floods].sort((a, b) => b.peak - a.peak);
  return (
    <>
      <Who place={place} towns={towns} line={grade === "blind" ? silence(place, now) : meansOf(place, grade)}><Badge grade={grade} /></Who>
      <Scroll>
        <div className="cards town">
          <Ruler place={place} cm={last?.[1] ?? null} name={fresh ? "Agora" : "Última leitura"} mute={!fresh} ahead={f ? [Math.min(...next.map((a) => a.cm)), most!] : null} />
          <Card title="Rio agora">
            <dl>
              <Fact label={last ? `Leitura ${ago(now - last[0])}` : "A régua não está enviando leitura"} big note={speed !== null && fresh ? speedOf(speed) : undefined}>{last ? metres(last[1]) : "sem leitura"}</Fact>
              <div className="pair">
                {last && fresh && <Fact label={over ? "Acima da inundação" : "Falta para inundar"}>{metres(Math.abs(place.flood - last[1]))}</Fact>}
                <Fact label="Inunda em">{metres(place.flood)}</Fact>
                {place.rain24 !== null && <Fact label="Chuva em 24 h">{decimal(place.rain24)} mm</Fact>}
              </div>
            </dl>
            {place.source === "PRESS" && <p className="hint">Nível de inundação publicado pela imprensa, sem documento oficial encontrado.</p>}
          </Card>
          <Card title={`Próximas ${hoursOf(place)} horas`} note={f ? `feita ${ago(now - f.made)}` : undefined}>
            {f ? <><dl><Fact label="Pode chegar a" big>{metres(most!)}</Fact></dl>
              <table className="record"><thead><tr><th scope="col">Daqui a</th><th scope="col">Provável</th><th scope="col">Pode chegar a</th></tr></thead><tbody>{next.map((a) => <tr key={a.h}><th scope="row">{a.h} horas</th><td className={a.cm >= place.flood ? "over" : ""}>{metres(a.cm)}</td><td className={a.high >= place.flood ? "over" : ""}>{metres(a.high)}</td></tr>)}</tbody></table>
              {hoursOf(place) > 12 && <p className="hint">Em cheia, o rio passou do “pode chegar a” em cerca de 2 de cada 10 vezes.</p>}</> : <p className="hint">Não há previsão para este lugar agora.</p>}
          </Card>
          <Card title="Ao alcance da água">
            {isStudied(place) ? <><Reach place={place} levels={[{ title: "Agora", cm: last && fresh ? last[1] : null }, { title: most === null ? "Na previsão" : `Se chegar a ${metres(most, false)}`, cm: most }]} /><p className="hint">{isRelief(place) ? "Construções contadas do alto, com galpões, na água estimada pelo relevo." : "Mostro o número mais alto: o provável é menor."}</p></> : <p className="hint">Ainda não há estudo de onde a água chega aqui.</p>}
          </Card>
          <Card title="Maiores enchentes aqui" note={place.floods.length ? `${place.floods.length} desde ${new Date(place.floods[0].start).getFullYear()}` : undefined}>{great.length ? <Floods floods={great.slice(0, 4)} /> : <p className="hint">Nenhuma enchente no registro desta régua.</p>}</Card>
          <Card title="Quanto cada aviso acerta aqui"><Record place={place} only={f?.warning} /></Card>
          <Card title="Réguas que ajudam a prever">
            {feeds.length ? <table className="record tight"><thead><tr><th scope="col">Régua</th><th scope="col">Nível</th><th scope="col">Últimas 3 h</th></tr></thead><tbody>{feeds.slice(0, 7).map((g) => <tr key={g.code}><th scope="row">{g.name}</th><td>{g.last && isSpeaking(g, now) ? metres(g.last[1]) : "—"}</td><td>{g.speed === null || !isSpeaking(g, now) ? "—" : rate(g.speed)}</td></tr>)}</tbody></table> : <p className="hint">A previsão daqui usa só a própria régua e a chuva.</p>}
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
  const checked = seen.radar ? `corrigida com ${seen.radar === 1 ? "uma cheia vista" : `${seen.radar} cheias vistas`} por radar nesta cidade${seen.may ? " e conferida com os satélites de maio de 2024" : ""}` : seen.may ? "conferida com os satélites de maio de 2024" : null;
  return `Aqui não existe estudo oficial de onde a água chega. O mapa é uma estimativa pela altura do terreno${checked ? `, ${checked}` : ". Ainda não há imagem de satélite de uma cheia daqui que sirva para conferir"}. Serve para ter ideia do tamanho, não para dizer se uma casa alaga.`;
}

const STREETS = 27;
export function Rise({ place, cm, towns, onMove, onNow }: { place: Place; cm: number; towns: Towns; onMove: (cm: number) => void; onNow: () => void }) {
  const step = stepAt(place, cm), over = cm >= place.flood, official = place.steps.some((s) => s.source === "outline"), near = place.streets.filter((s) => s.level <= cm).sort((a, b) => b.level - a.level || Number(b.main) - Number(a.main)), came = place.floods.filter((f) => f.peak >= cm).sort((a, b) => b.peak - a.peak);
  return (
    <>
      <Who place={place} towns={towns} line="Arraste a régua ou o gráfico para subir o rio."><button type="button" className="quiet" onClick={onNow}>Nível de agora</button></Who>
      <Scroll>
        <div className="cards town">
          <Ruler place={place} cm={cm} name="Neste nível" onMove={onMove} />
          <Card title="Com o rio em"><dl><Fact label={cm === place.flood ? "É o nível de inundação" : over ? `${metres(cm - place.flood)} acima da inundação` : `${metres(place.flood - cm)} abaixo da inundação`} big>{metres(cm)}</Fact>
            {!isRelief(place) && <Fact label="Tempo desde o nível de inundação" note={!over ? undefined : !step || step.hours === null ? "Nenhuma enchente medida do começo ao fim chegou aqui." : step.fastest! < step.hours ? `Na mais rápida, ${span(step.fastest!)}` : undefined}>{!over ? "—" : !step || step.hours === null ? "sem medida" : span(step.hours)}</Fact>}</dl></Card>
          <Card title={`${Things(place)} alcançadas`}><dl><Fact label={isRelief(place) ? "Contadas do alto, com galpões" : step?.homeHigh ? `Mais provável: ${count(step.home)}` : `As primeiras, perto de ${metres(place.flood)}`} big>{step?.homeHigh ? `até ${count(step.homeHigh)}` : "nenhuma"}</Fact>
            <div className="pair"><Fact label="Escolas">{step?.schoolHigh ? `até ${count(step.schoolHigh)}` : "nenhuma"}</Fact><Fact label="Unidades de saúde">{step?.healthHigh ? `até ${count(step.healthHigh)}` : "nenhuma"}</Fact></div></dl></Card>
          <Card title="Enchentes que chegaram aqui" note={`${came.length} de ${place.floods.length}`}>{came.length ? <Floods floods={came.slice(0, 5)} /> : <p className="hint">Nenhuma do registro chegou a este nível.</p>}</Card>
          <Card title="De onde vem esta água"><p className="hint">{official ? studied(place) : source(place)}</p></Card>
          {official
            ? <Card title="Ruas alcançadas" note={near.length > STREETS ? `${near.length}, das últimas às primeiras` : String(near.length)} wide className="streets">{near.length ? <ul>{near.slice(0, near.length > STREETS ? STREETS - 1 : STREETS).map((s) => <li key={`${s.name}${s.bridge}`}><span>{s.bridge ? `Acesso da ponte, ${s.name}` : s.name}</span><em>{metres(s.level, false)}</em></li>)}{near.length > STREETS && <li className="more">e mais {near.length - STREETS + 1}, já com água antes</li>}</ul> : <p className="hint">Nenhuma rua com nome é alcançada neste nível.</p>}</Card>
            : <Card title="Conforme o rio sobe" wide><Reach place={place} levels={[0, 100, 200, 300, 400].map((up) => place.flood + up).filter((l) => l <= place.steps.at(-1)!.level).map((l) => ({ title: metres(l, false), cm: l }))} /></Card>}
        </div>
      </Scroll>
    </>
  );
}

/** The level that is being tried, over the map: it changes while the river is dragged or climbs by itself. */
export const Climb = ({ place, cm, playing, note, onPlay }: { place: Place; cm: number; playing: boolean; note: string | null; onPlay: () => void }) => (
  <div className="climb">
    <header><p><strong>{place.name}</strong> com o rio em</p><b>{metres(cm)}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : "Simular a subida"}</button></header>
    {note && <p className="note">{note}</p>}
  </div>
);
