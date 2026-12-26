"use client";

import { ago, count, decimal, metres, rate, signed, span, speedOf } from "@/lib/format";
import { gradeOf, GRADES, hoursOf, isFresh, isSpeaking, isStudied, levelOf, MEANS, meansOf, mostOf, NAMES, outlines, rareOf, share, silence, stepAt, summary, type Grade } from "@/lib/risk";
import type { Gauge, Place, Warning } from "@/lib/types";
import { Ruler } from "./Ruler";
import { Fact, Scroll } from "./ui";

const HOUR = 3_600_000;
export const Badge = ({ grade }: { grade: Grade }) => <span className={`badge ${grade}`}><i />{NAMES[grade]}</span>;

/** What the water reaches at a level. The most comes first, the likely count beside it. */
function Reach({ place, cm, when }: { place: Place; cm: number; /** Of a level that did not come yet. */ when?: string }) {
  const step = stepAt(place, cm);
  if (!isStudied(place)) return null;
  if (!step || !step.homeHigh) return <Fact label={`Casas alcançadas${when ?? ""}`} big note={`As primeiras casas são alcançadas perto de ${metres(place.flood)}.`}>nenhuma</Fact>;
  return (
    <>
      <Fact label={`Casas alcançadas${when ?? ""}`} big note={`Mais provável: ${count(step.home)}`}>até {count(step.homeHigh)}</Fact>
      <div className="pair">
        <Fact label="Escolas">até {count(step.schoolHigh)}</Fact>
        <Fact label="Postos e clínicas">até {count(step.healthHigh)}</Fact>
      </div>
    </>
  );
}

const WARN: Exclude<Warning, "none">[] = ["alarm", "attention", "observation"];
function Record({ place, only }: { place: Place; only?: Warning }) {
  return (
    <table className="record">
      <caption>Quanto cada aviso acerta aqui</caption>
      <thead><tr><th scope="col">Aviso</th><th scope="col">Avisadas</th><th scope="col">Antes</th><th scope="col">Falsos/ano</th></tr></thead>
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
            {top >= place.flood - 100 && <Reach place={place} cm={top} when={ahead ? ` se chegar a ${metres(top)}` : undefined} />}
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
  const step = stepAt(place, cm), over = cm >= place.flood, drawn = outlines(place).length > 0, near = place.streets.filter((s) => s.level <= cm).sort((a, b) => b.level - a.level || Number(b.main) - Number(a.main)), came = place.floods.filter((f) => f.peak >= cm).length;
  return (
    <>
      <header><div><h2>{place.name}</h2><p>Arraste a régua para subir o rio</p></div><button type="button" className="quiet" onClick={onNow}>Voltar ao nível de agora</button></header>
      <div className="stand">
        <Ruler place={place} cm={cm} onMove={onMove} />
        <Scroll>
          <dl>
            <Fact label="Com o rio em" big note={over ? `${metres(cm - place.flood)} acima do nível de inundação` : `${metres(place.flood - cm)} abaixo do nível de inundação`}>{metres(cm)}</Fact>
            <Reach place={place} cm={cm} />
            {over && step && <Fact label="Tempo desde o nível de inundação" note={step.hours === null ? "Nenhuma enchente medida do começo ao fim chegou a este nível." : step.fastest! < step.hours ? `Na mais rápida, ${span(step.fastest!)}` : undefined}>{step.hours === null ? "sem medida" : span(step.hours)}</Fact>}
            <Fact label="Enchentes que chegaram aqui" note={`${place.floods.length} enchentes no registro, desde ${new Date(place.floods[0]?.start ?? 0).getFullYear()}`}>{over ? count(came) : "—"}</Fact>
          </dl>
          {drawn && (near.length > 0
            ? <div className="streets"><h3>Ruas alcançadas <small>{near.length}</small></h3><ul>{near.slice(0, 40).map((s) => <li key={`${s.name}${s.bridge}`}>{s.bridge ? `Acesso da ponte, ${s.name}` : s.name}<em>{metres(s.level, false)}</em></li>)}</ul></div>
            : <p className="hint">Nenhuma rua com nome é alcançada neste nível.</p>)}
          {!drawn && <p className="hint">{place.steps[0]?.source === "countryside" ? "Zona rural: a conta vem só do relevo num raio de 3 km e não tem com o que ser conferida." : "Aqui não existe mapa oficial de alagamento por nível. A conta vem do relevo e das marcas de 2024, por isso não digo quais ruas alagam."}</p>}
        </Scroll>
      </div>
    </>
  );
}

/** Nothing chosen: where to look first with the evidence, or the place closest to its flood level, and what each colour means. */
export function Overview({ places, gauges, now, onChoose }: { places: Place[]; gauges: Gauge[]; now: number; onChoose: (slug: string) => void }) {
  const rank = (p: Place) => GRADES.indexOf(gradeOf(p, now)), near = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0));
  const warned = places.filter((p) => gradeOf(p, now) !== "none").sort((a, b) => rank(a) - rank(b) || near(b) - near(a)), shown = warned.length ? warned : [...places].sort((a, b) => near(b) - near(a)).slice(0, 1);
  const own = new Set(places.map((p) => p.gauge)), others = gauges.filter((g) => !own.has(g.code) && isSpeaking(g, now)), rare = others.filter((g) => rareOf(g) === 2).sort((a, b) => (b.speed ?? 0) - (a.speed ?? 0));
  return (
    <>
      <header><div><h2>{summary(places.map((p) => gradeOf(p, now)))}</h2><p>{places.length} lugares com nível de inundação definido e mais {others.length} réguas falando agora</p></div></header>
      <Scroll>
        <h3>{warned.length ? "Onde olhar primeiro" : "Mais perto de inundar"}</h3>
        <ul className="first">
          {shown.map((p) => {
            const most = mostOf(p), grade = gradeOf(p, now), step = most === null ? null : stepAt(p, most);
            return (
              <li key={p.slug}><button type="button" onClick={() => onChoose(p.slug)}>
                <span><b>{p.name}</b><Badge grade={grade} /></span>
                <em>{grade === "blind" ? silence(p, now) : `${levelOf(p, now)} agora${most === null ? "" : `, até ${metres(most)} em ${hoursOf(p)} horas`}; inunda em ${metres(p.flood)}.${step?.homeHigh ? ` Se chegar lá, até ${count(step.homeHigh)} casas.` : ""}`}</em>
              </button></li>
            );
          })}
        </ul>
        {rare.length > 0 && <table className="record rare"><caption>Sem nível de inundação definido, mas muito acima do comum</caption><thead><tr><th scope="col">Régua</th><th scope="col">Acima do comum</th><th scope="col">Últimas 3 h</th></tr></thead><tbody>{rare.slice(0, 8).map((g) => <tr key={g.code}><th scope="row">{g.name}<small>{g.river}, {g.town}</small></th><td>{signed(g.last![1] - g.marks![0])}</td><td>{g.speed === null ? "—" : rate(g.speed)}</td></tr>)}</tbody></table>}
        <h3>O que cada aviso quer dizer</h3>
        <ul className="legend">{GRADES.map((g) => <li key={g}><Badge grade={g} /><p>{MEANS[g]}</p></li>)}</ul>
        <p className="hint">Este painel é um apoio para quem acompanha o rio. O aviso diz onde olhar; uma pessoa confere os dados antes de agir. Ele não substitui a Defesa Civil: em emergência, ligue 199.</p>
      </Scroll>
    </>
  );
}
