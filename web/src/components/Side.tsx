"use client";

import { ago, count, decimal, metres, rate, span, speedOf } from "@/lib/format";
import { gradeOf, hoursOf, isFresh, isSpeaking, isRelief, isStudied, meansOf, mostOf, NAMES, silence, stepAt, thingsOf } from "@/lib/risk";
import type { Gauge, Place, Warning } from "@/lib/types";
import { Icon, type IconName } from "./Icon";
import { Badge } from "./Mark";
import { Ruler } from "./Ruler";
import { Fact, Scroll } from "./ui";

const HOUR = 3_600_000;
const Things = (p: Place) => (isRelief(p) ? "Construções" : "Casas");

/** What the water reaches at a level. The most comes first, the likely count beside it. */
function Reach({ place, cm, when }: { place: Place; cm: number; /** Of a level that did not come yet. */ when?: string }) {
  const step = stepAt(place, cm);
  if (!isStudied(place)) return null;
  if (!step || !step.homeHigh) return <Fact label={`${Things(place)} alcançadas${when ?? ""}`} big note={`As primeiras são alcançadas perto de ${metres(place.flood)}.`}>nenhuma</Fact>;
  return (
    <>
      <Fact label={`${Things(place)} alcançadas${when ?? ""}`} big note={isRelief(place) ? "Contadas do alto, com galpões, na água estimada pelo relevo" : `Mais provável: ${count(step.home)}`}>até {count(step.homeHigh)}</Fact>
      <div className="pair">
        <Fact label="Escolas">{step.schoolHigh ? `até ${count(step.schoolHigh)}` : "nenhuma"}</Fact>
        <Fact label="Postos e clínicas">{step.healthHigh ? `até ${count(step.healthHigh)}` : "nenhum"}</Fact>
      </div>
    </>
  );
}

const WARN: Exclude<Warning, "none">[] = ["alarm", "attention", "observation"];
function Record({ place, only }: { place: Place; only?: Warning }) {
  return (
    <table className="record">
      <caption>Quanto cada aviso acerta aqui</caption>
      <thead><tr><th scope="col">Aviso</th><th scope="col">Avisadas</th><th scope="col">Antecedência</th><th scope="col">Falsos por ano</th></tr></thead>
      <tbody>{WARN.map((w) => { const s = place.scores[w]; return s && <tr key={w} className={only === w ? "on" : ""}><th scope="row"><i className={w} />{NAMES[w]}</th><td>{s.warned} de {s.floods}</td><td>{count(s.median)} h</td><td>{decimal(s.falsePerYear)}</td></tr>; })}</tbody>
    </table>
  );
}

export function Now({ place, gauges, now }: { place: Place; gauges: Gauge[]; now: number }) {
  const feeds = place.feeds.flatMap((code) => gauges.find((g) => g.code === code) ?? []), next = place.forecast?.ahead ?? [], grade = gradeOf(place, now), last = place.hours.at(-1), f = place.forecast, most = mostOf(place), fresh = isFresh(place, now), before = last && place.hours.findLast(([at]) => at <= last[0] - 3 * HOUR);
  const speed = last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null, over = last && fresh ? last[1] >= place.flood : false, top = Math.max(most ?? 0, fresh ? last![1] : 0), ahead = most !== null && (!last || most > last[1]);
  return (
    <>
      <header><div><h2>{place.name}</h2><p>{place.river}</p></div><Badge grade={grade} /></header>
      <div className="stand">
        <Ruler place={place} cm={last?.[1] ?? null} mute={!fresh} ahead={f ? [Math.min(...next.map((a) => a.cm)), most!] : null} />
        <Scroll>
          <p className="means">{grade === "blind" ? silence(place, now) : meansOf(place, grade)}</p>
          <dl>
            <Fact label={fresh || !last ? "Rio agora" : `Rio ${ago(now - last[0])}`} big note={last ? `${speed === null || !fresh ? "" : `${speedOf(speed)} · `}leitura ${ago(now - last[0])}` : "A régua não está enviando leitura."}>{last ? metres(last[1]) : "sem leitura"}</Fact>
            {f && <Fact label={`Nas próximas ${hoursOf(place)} horas`} note={`Previsão feita ${ago(now - f.made)}. ${hoursOf(place) > 12 ? "Em cheia, o rio passou deste valor em cerca de 2 de cada 10 vezes" : ""}`}>até {metres(most!)}</Fact>}
            {f && <table className="record ahead"><thead><tr><th scope="col">Daqui a</th><th scope="col">Provável</th><th scope="col">Pode chegar a</th></tr></thead><tbody>{next.map((a) => <tr key={a.h}><th scope="row">{a.h} horas</th><td className={a.cm >= place.flood ? "over" : ""}>{metres(a.cm)}</td><td className={a.high >= place.flood ? "over" : ""}>{metres(a.high)}</td></tr>)}</tbody></table>}
            {last && fresh && <Fact label={over ? "Acima do nível de inundação" : "Falta para inundar"} note={`Inunda em ${metres(place.flood)}${place.source === "PRESS" ? ". Nível publicado pela imprensa, sem documento oficial encontrado" : ""}`}>{metres(Math.abs(place.flood - last[1]))}</Fact>}
            {over && <Reach place={place} cm={last![1]} when=" agora" />}
            {(!over || stepAt(place, top) !== stepAt(place, last![1])) && top >= place.flood - 100 && <Reach place={place} cm={top} when={ahead ? ` se chegar a ${metres(top)}` : undefined} />}
            {place.rain24 !== null && <Fact label="Chuva na régua em 24 horas">{decimal(place.rain24)} mm</Fact>}
          </dl>
          {feeds.length > 0 && (
            <table className="record">
              <caption>Réguas que mais ajudam a prever aqui</caption>
              <thead><tr><th scope="col">Régua</th><th scope="col">Nível</th><th scope="col">Últimas 3 h</th></tr></thead>
              <tbody>{feeds.map((g) => <tr key={g.code}><th scope="row">{g.name}<small>{g.river}</small></th><td>{g.last && isSpeaking(g, now) ? metres(g.last[1]) : "—"}</td><td>{g.speed === null || !isSpeaking(g, now) ? "—" : rate(g.speed)}</td></tr>)}</tbody>
            </table>
          )}
          <Record place={place} only={f?.warning} />
        </Scroll>
      </div>
    </>
  );
}

export function Rise({ place, cm, onMove, onNow }: { place: Place; cm: number; onMove: (cm: number) => void; onNow: () => void }) {
  const step = stepAt(place, cm), over = cm >= place.flood, official = place.steps.some((s) => s.source === "outline"), near = place.streets.filter((s) => s.level <= cm).sort((a, b) => b.level - a.level || Number(b.main) - Number(a.main)), came = place.floods.filter((f) => f.peak >= cm).length;
  return (
    <>
      <header><div><h2>{place.name}</h2><p>Arraste a régua para subir o rio</p></div><button type="button" className="quiet" onClick={onNow}>Nível de agora</button></header>
      <div className="stand">
        <Ruler place={place} cm={cm} onMove={onMove} />
        <Scroll>
          <dl>
            <Fact label="Com o rio em" big note={over ? `${metres(cm - place.flood)} acima do nível de inundação` : `${metres(place.flood - cm)} abaixo do nível de inundação`}>{metres(cm)}</Fact>
            {step && <Fact label={`${Things(place)} alcançadas`} note={step.homeHigh ? (isRelief(place) ? "Contadas do alto, com galpões" : `Mais provável: ${count(step.home)}`) : `As primeiras são alcançadas perto de ${metres(place.flood)}.`}>{step.homeHigh ? `até ${count(step.homeHigh)}` : "nenhuma"}</Fact>}
            {over && step && !isRelief(place) && <Fact label="Tempo desde o nível de inundação" note={step.hours === null ? "Nenhuma enchente medida do começo ao fim chegou a este nível." : step.fastest! < step.hours ? `Na mais rápida, ${span(step.fastest!)}` : undefined}>{step.hours === null ? "sem medida" : span(step.hours)}</Fact>}
            <Fact label="Enchentes que chegaram aqui" note={`${place.floods.length} enchentes no registro, desde ${new Date(place.floods[0]?.start ?? 0).getFullYear()}`}>{over ? count(came) : "—"}</Fact>
          </dl>
          {official && (near.length > 0
            ? <div className="streets"><h3>Ruas alcançadas <small>{near.length}</small></h3><ul>{near.slice(0, 40).map((s) => <li key={`${s.name}${s.bridge}`}>{s.bridge ? `Acesso da ponte, ${s.name}` : s.name}<em>{metres(s.level, false)}</em></li>)}</ul></div>
            : <p className="hint">Nenhuma rua com nome é alcançada neste nível.</p>)}
          {!official && <p className="hint">{isRelief(place) ? "Aqui não existe estudo oficial de onde a água chega. O mapa é uma estimativa: a altura do terreno comparada com a do rio. Em 15 cidades conferidas com os satélites de maio de 2024, a água desenhada coincidiu de 74% a 95%. Serve para ter ideia do tamanho, não para dizer se uma casa alaga." : place.steps[0]?.source === "countryside" ? "Zona rural: a água e a conta vêm só do relevo, num raio de 3 km, e não têm com o que ser conferidas." : "Aqui não existe mapa oficial de alagamento por nível. A água do mapa é uma estimativa: o que os satélites viram em maio de 2024, preenchido pelo relevo. Por isso não digo quais ruas alagam."}</p>}
        </Scroll>
      </div>
    </>
  );
}

/** What the water does to the town at a level, over the map: it changes while the river is dragged or climbs by itself. */
export function Climb({ place, cm, playing, note, onPlay }: { place: Place; cm: number; playing: boolean; note: string | null; onPlay: () => void }) {
  const step = stepAt(place, cm), top = place.steps.at(-1)!, streets = place.streets.filter((s) => s.level <= cm).length, rows: [IconName, string, number, number][] = [["home", thingsOf(place), step?.homeHigh ?? 0, top.homeHigh], ["school", "escolas", step?.schoolHigh ?? 0, top.schoolHigh], ["health", "postos e clínicas", step?.healthHigh ?? 0, top.healthHigh], ...(place.streets.length ? [["street", "ruas com nome", streets, place.streets.length] as [IconName, string, number, number]] : [])];
  return (
    <div className="climb">
      <header><p><strong>{place.name}</strong> com o rio em</p><b>{metres(cm)}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? "Pausar" : "Simular a subida"}</button></header>
      <ul>{rows.map(([icon, name, n, most]) => <li key={name} className={n ? "" : "none"}><Icon name={icon} /><b>{n ? `até ${count(n)}` : "0"}</b><span>{name}</span><i><u style={{ transform: `scaleX(${most ? Math.min(1, n / most) : 0})` }} /></i></li>)}</ul>
      {note && <p className="note">{note}</p>}
    </div>
  );
}
