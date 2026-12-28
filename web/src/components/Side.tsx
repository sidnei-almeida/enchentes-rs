"use client";

import { proofOf, SAID } from "@/lib/proof";
import { alsoAt, drawnOf, gradeOf, homesAt, hoursOf, isFresh, isSpeaking, isRelief, isStudied, meansOf, mostOf, namesOf, seenBy, seenOf, silence, sinceOf, speaks, stepAt } from "@/lib/risk";
import type { Say } from "@/lib/say";
import type { Flood, Gauge, Place, Warning } from "@/lib/types";
import { Icon } from "./Icon";
import { Badge } from "./Mark";
import { Pace } from "./Pace";
import { Ruler } from "./Ruler";
import { useSay } from "./Say";
import { Others, Spots } from "./Spots";
import { Card, Fact, Scroll } from "./ui";
import { Who, type Towns } from "./Who";

const HOUR = 3_600_000;


/** What the water reaches at some levels, side by side. */
function Reach({ place, levels }: { place: Place; levels: { title: string; cm: number | null }[] }) {
  const { t, count, upTo } = useSay(), [before, after] = upTo("|").split("|"), some = (n: number) => (n ? <><span className="up-to">{before}</span>{count(n)}{after}</> : t("nenhuma", "none")), row = (name: string, of: (cm: number) => number) => <tr><th scope="row">{name}</th>{levels.map(({ cm }, i) => { const n = cm === null ? 0 : of(cm); return <td key={i} className={n ? "over" : ""}>{cm === null ? "—" : some(n)}</td>; })}</tr>;
  return (
    <table className="record reach">
      <thead><tr><th scope="col"><span className="all-up-to">{before.trim()}</span></th>{levels.map((l) => <th key={l.title} scope="col">{l.title}</th>)}</tr></thead>
      <tbody>{row(t("Casas", "Homes"), (cm) => homesAt(place, cm))}{row(t("Escolas", "Schools"), (cm) => alsoAt(place, cm)?.school ?? 0)}{row(t("Saúde", "Health"), (cm) => alsoAt(place, cm)?.health ?? 0)}{row(t("Polícia, bombeiros", "Police, fire"), (cm) => alsoAt(place, cm)?.safety ?? 0)}{row(t("Empresas", "Businesses"), (cm) => alsoAt(place, cm)?.firm ?? 0)}</tbody>
    </table>
  );
}

/** How each warning did here: a point for each flood, and the three numbers that say how much it can be trusted. */
function Record({ place, only }: { place: Place; only?: Warning }) {
  const s = useSay(), { t, count, decimal } = s, names = namesOf(s), own = SAID.filter((w) => place.scores[w]);
  if (!own.length) return <p className="hint">{t("Os avisos daqui ainda não foram testados em enchentes passadas.", "The warnings here have not been tested on past floods yet.")}</p>;
  return (
    <>
      <div className="trust">{own.map((w) => { const proof = proofOf(place, w)!; return (
        <section key={w} className={`${w} ${only === w ? "on" : ""}`}>
          <h4>{names[w]}<span className="points" aria-hidden>{Array.from({ length: proof.floods }, (_, i) => <u key={i} className={i < proof.warned ? "hit" : ""} />)}</span></h4>
          <dl><div><dt>{t("avisadas", "warned")}</dt><dd>{proof.warned} {t("de", "of")} {proof.floods}</dd></div><div><dt>{t("antes", "before")}</dt><dd>{proof.hours === null ? t("sem conta", "unknown") : `${count(proof.hours)} h`}</dd></div><div><dt>{t("falsos por ano", "false a year")}</dt><dd>{decimal(proof.falsePerYear)}</dd></div></dl>
        </section>
      ); })}</div>
      <p className="hint">{t("Cada ponto é uma enchente. Cheio, foi avisada com 3 horas ou mais.", "A filled dot is a flood warned 3 hours or more before.")}</p>
    </>
  );
}

/** The gauges that the forecast reads, and when they are few, others near by that a person may want to look at too. */
function Feeds({ place, gauges, now }: { place: Place; gauges: Gauge[]; now: number }) {
  const { t, metres, rate } = useSay(), feeds = place.feeds.flatMap((code) => gauges.find((g) => g.code === code) ?? []).slice(0, 8), far = (g: Gauge) => Math.hypot((g.lon - place.lon) * 0.87, g.lat - place.lat);
  const near = feeds.length > 4 ? [] : gauges.filter((g) => g.code !== place.gauge && g.name !== place.name && !feeds.includes(g) && isSpeaking(g, now)).sort((a, b) => far(a) - far(b)).slice(0, 6 - feeds.length);
  const row = (g: Gauge) => <div key={g.code}><span>{g.name}</span><em>{g.last && isSpeaking(g, now) ? metres(g.last[1]) : t("sem leitura", "no reading")}</em><em>{g.speed === null || !isSpeaking(g, now) ? "—" : rate(g.speed)}</em></div>;
  return (
    <div className="feeds" style={{ "--rows": feeds.length + near.length + 1 + (near.length ? 1 : 0) } as React.CSSProperties}>
      <p><span>{feeds.length ? "" : t("Nenhuma: a previsão usa a própria régua e a chuva", "None: the forecast uses the gauge itself and the rain")}</span><em>{t("nível", "level")}</em><em>{t("últimas 3 h", "last 3 h")}</em></p>
      {feeds.map(row)}{near.length > 0 && <p><span>{t("Por perto, só para olhar", "Nearby, just to look at")}</span></p>}{near.map(row)}
    </div>
  );
}


/** The floods on record that a card has room for, each one as high as it went over the flood level. */
const Floods = ({ floods, place }: { floods: Flood[]; place: Place }) => {
  const { metres, monthOf } = useSay(), most = Math.max(...place.floods.map((f) => f.peak - place.flood), 1);
  return <div className="greats" style={{ "--rows": floods.length } as React.CSSProperties}>{floods.map((f) => <div key={f.start}><span>{monthOf(f.top)}</span><div className="thread"><i style={{ width: `${Math.max(1, ((f.peak - place.flood) / most) * 100)}%` }} /></div><em>{metres(f.peak)}</em></div>)}</div>;
};

export function Now({ place, gauges, now, towns, radar, onRadar, onClose }: { place: Place; gauges: Gauge[]; now: number; towns: Towns; /** The map is showing what the radar saw. */ radar: boolean; onRadar: () => void; onClose: () => void }) {
  const s = useSay(), { t, ago, count, dayOf, decimal, hourOf, metres, speedOf } = s;
  const next = place.forecast?.ahead ?? [], grade = gradeOf(place, now), last = place.hours.at(-1), f = place.forecast, most = mostOf(place), fresh = isFresh(place, now), on = speaks(place, now), before = last && place.hours.findLast(([at]) => at <= last[0] - 3 * HOUR);
  const speed = last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null, over = last && fresh ? last[1] >= place.flood : false, great = [...place.floods].sort((a, b) => b.peak - a.peak);
  // The hours of the forecast count from when it was made, and the reader counts from now.
  const left = (h: number) => { const n = Math.round((f!.hour + h * HOUR - now) / HOUR); return n < 1 ? t("menos de 1 h", "less than 1 h") : `${n} h`; }, near = (cm: number) => metres(cm, false).replace(" ", "\u00a0");
  return (
    <>
      <Who place={place} towns={towns} onClose={onClose} line={grade === "blind" ? silence(s, place, now) : `${meansOf(s, place, grade)} ${sinceOf(s, place, now)}`.trim()}><Badge grade={grade} /></Who>
      <Scroll>
        <div className="cards town">
          <Ruler place={place} cm={last?.[1] ?? null} name={on ? t("Agora", "Now") : t("Última leitura", "Last reading")} mute={!on} ahead={f ? [Math.min(...next.map((a) => a.cm)), most!] : null} />
          <Card title={on ? t("Rio agora", "River now") : t("Rio na última leitura", "River at the last reading")}>
            <dl><Fact label={last ? `${t("Leitura", "Read")} ${ago(now - last[0])}` : t("A régua não está enviando leitura", "The gauge is not sending readings")} big note={speed === null || !fresh ? undefined : on ? speedOf(speed) : `${speedOf(speed)}, ${t("na leitura", "at that time")}`}>{last ? metres(last[1]) : t("sem leitura", "no reading")}</Fact></dl>
            <Pace hours={place.hours} />
            <dl className="foot">
              <div className="pair">
                {last && fresh && <Fact label={over ? t("Acima da inundação", "Above flood level") : t("Falta para inundar", "Below flood level")}>{metres(Math.abs(place.flood - last[1]))}</Fact>}
                <Fact label={t("Inunda em", "Floods at")}>{metres(place.flood)}</Fact>
                {place.rain24 !== null && <Fact label={t("Chuva em 24 h", "Rain in 24 h")}>{decimal(place.rain24)} mm</Fact>}
              </div>
            </dl>
            {place.pass && <button type="button" className="sky" aria-pressed={radar} onClick={onRadar}><span>{t("Radar do satélite", "Satellite radar")}, {dayOf(place.pass.at)} {t("às", "at")} {hourOf(place.pass.at)}</span><em>{seenBy(s, place.pass, place.flood)}</em></button>}
            {place.source === "PRESS" && <p className="hint">{t("Nível de inundação publicado pela imprensa, sem documento oficial encontrado.", "Flood level as published by the press: no official document was found.")}</p>}
          </Card>
          <Card title={t(`Próximas ${hoursOf(place)} horas`, `Next ${hoursOf(place)} hours`)} note={f ? `${t("feita", "made")} ${ago(now - f.made)}` : undefined}>
            {f ? <><dl><Fact label={t("Pode chegar a", "Could reach")} big>{metres(most!)}</Fact></dl>
              <table className="record"><thead><tr><th scope="col">{t("Daqui a", "In")}</th><th scope="col">{t("Provável", "Likely")}</th><th scope="col">{t("Pode chegar a", "Could reach")}</th></tr></thead><tbody>{next.map((a) => <tr key={a.h}><th scope="row">{left(a.h)}<small>{hourOf(f.hour + a.h * HOUR)}</small></th><td className={a.cm >= place.flood ? "over" : ""}>{metres(a.cm)}</td><td className={a.high >= place.flood ? "over" : ""}>{metres(a.high)}</td></tr>)}</tbody></table>
              {hoursOf(place) > 12 && <p className="hint">{t("Em cheia, o rio passou do “pode chegar a” em cerca de 2 de cada 10 vezes.", "In a flood, the river went above “could reach” about 2 times in 10.")}</p>}</> : <p className="hint">{t("Não há previsão para este lugar agora.", "There is no forecast for this place right now.")}</p>}
          </Card>
          <Card title={t("Ao alcance da água", "Within reach of the water")}>
            {isStudied(place) ? <><Reach place={place} levels={[{ title: on ? t("Agora", "Now") : t("Na última leitura", "At the last reading"), cm: last && fresh ? last[1] : null }, { title: most === null ? t("Na previsão", "In the forecast") : t(`Se chegar a ${near(most)}`, `If it reaches ${near(most)}`), cm: most }, ...(great.length ? [{ title: t(`Na maior, ${near(great[0].peak)}`, `In the greatest, ${near(great[0].peak)}`), cm: great[0].peak }] : [])]} /><p className="hint">{isRelief(place) ? t("Endereços do Censo 2022 na água estimada pelo relevo.", "2022 Census addresses, on estimated water.") : t("Mostro o número mais alto: o provável é menor.", "These are the highest numbers: the likely ones are lower.")}</p></> : <p className="hint">{t("Ainda não há estudo de onde a água chega aqui.", "There is no study yet of where the water gets to here.")}</p>}
          </Card>
          <Card title={t("Maiores enchentes aqui", "Greatest floods here")} note={place.floods.length ? `${count(place.floods.length)} ${t("desde", "since")} ${new Date(place.floods[0].start).getFullYear()}` : undefined}>{great.length ? <Floods floods={great.slice(0, 6)} place={place} /> : <p className="hint">{t("Nenhuma enchente no registro desta régua.", "This gauge has no flood on record.")}</p>}</Card>
          <Card title={t("Quanto cada aviso acerta aqui", "How well each warning does here")}><Record place={place} only={f?.warning} /></Card>
          <Card title={t("Réguas que ajudam a prever", "Gauges that help to forecast")}>
            <Feeds place={place} gauges={gauges} now={now} />
          </Card>
        </div>
      </Scroll>
    </>
  );
}

/** Where the water on the map comes from, and whether anybody checked it in this town. */
const studied = ({ t }: Say, place: Place) => drawnOf(place)?.guess
  ? t("As casas e as ruas vêm do estudo oficial do Serviço Geológico do Brasil, que só cobre esta margem. No mapa, para as duas margens valerem o mesmo, a água é a que os satélites viram em maio de 2024, preenchida pela altura do terreno.",
    "The homes and streets come from the official study of the Geological Survey of Brazil, which covers this bank only. On the map, so that both banks are treated alike, the water is what the satellites saw in May 2024, filled in by the height of the ground.")
  : t("Do mapa oficial de alagamento do Serviço Geológico do Brasil, feito nível por nível. Longe da cidade ele acaba, e dali em diante a água segue pela altura do terreno até voltar ao leito.",
    "From the official flood map of the Geological Survey of Brazil, made level by level. It ends away from the town, and from there on the water follows the height of the ground until it is back in the riverbed.");
function source({ t }: Say, place: Place): string {
  const seen = seenOf(place), known = isRelief(place) || place.steps[0]?.source === "countryside";
  if (!known) return t("Aqui não existe mapa oficial de alagamento por nível. A água é uma estimativa: o que os satélites viram em maio de 2024, preenchido pelo relevo. Por isso não digo quais ruas alagam.",
    "There is no official flood map by level here. The water is an estimate: what the satellites saw in May 2024, filled in by the terrain. That is why no list of flooded streets is given.");
  const may = t("conferida com os satélites de maio de 2024", "checked against the satellites of May 2024"), checked = seen.above ? `${t(`corrigida com ${seen.above} cheias vistas por satélite nesta cidade`, `corrected with ${seen.above} floods seen by satellite in this town`)}${seen.may ? `${t(" e ", " and ")}${may}` : ""}` : seen.may ? may : null;
  return `${t("Aqui não existe estudo oficial de onde a água chega. O mapa é uma estimativa pela altura do terreno", "There is no official study of where the water gets to here. The map is an estimate from the height of the ground")}${checked ? `, ${checked}` : t(". Ainda não há imagem de satélite de uma cheia daqui que sirva para conferir", ". There is no satellite image yet of a flood here that is good enough to check it")}. ${t("Serve para ter ideia do tamanho, não para dizer se uma casa alaga.", "It gives an idea of the size, and cannot tell whether one house floods.")}`;
}

/** How far along something is, on a line that ends somewhere known. */
export const Way = ({ part, told, end }: { part: number; told: string; end: string }) => <div className="share"><div className="thread"><i style={{ width: `${Math.min(100, Math.max(0, part * 100))}%` }} /></div><p><span>{told}</span><em>{end}</em></p></div>;
/** How much of all that the highest water of the study reaches is already wet. */
export const Share = ({ part, whole, told }: { part: number; whole: number; told: string }) => { const { t, count } = useSay(); return whole > 0 && <div className="share"><div className="thread"><i style={{ width: `${Math.min(100, (part / whole) * 100)}%` }} /></div><p><span>{part / whole < 0.01 && part ? t("menos de 1", "less than 1") : Math.round((part / whole) * 100)}% {told}</span><em>{count(whole)}</em></p></div>; };

/** Metre by metre, what gets wet: a click takes the river there. */
function Levels({ place, cm, onMove }: { place: Place; cm: number; onMove: (cm: number) => void }) {
  const { t, count, metres, upTo } = useSay(), first = place.steps[0].level, last = place.steps.at(-1)!.level, by = Math.max(50, Math.ceil((last - place.flood) / 8 / 50) * 50), levels = Array.from({ length: 9 }, (_, i) => place.flood + i * by).filter((l) => l <= last && l >= first - by), most = Math.max(1, place.steps.at(-1)!.homeHigh);
  const on = levels.reduce((a, l) => (Math.abs(l - cm) < Math.abs(a - cm) ? l : a), levels[0]), said = (n: number | undefined) => (n ? upTo(count(n)) : "—");
  return (
    <div className="levels short" style={{ "--rows": levels.length + 1 } as React.CSSProperties}>
      <p><span>{t("nível", "level")}</span><em /><em>{t("casas", "homes")}</em><em>{t("já chegaram", "got here")}</em></p>
      {levels.map((l) => { const s = stepAt(place, l), floods = place.floods.filter((f) => f.peak >= l).length; return (
        <button key={l} type="button" className={Math.abs(on - cm) <= by / 2 && l === on ? "on" : ""} onClick={() => onMove(l)}>
          <span>{metres(l, false)}</span><div className="thread">{s?.homeHigh ? <i style={{ width: `${(s.homeHigh / most) * 100}%` }} /> : null}</div><em className={s?.homeHigh ? "" : "no"}>{said(s?.homeHigh)}</em>
          <em className={floods ? "" : "no"}>{floods === 0 ? t("nunca", "never") : floods === 1 ? t("1 vez", "once") : `${floods} ${t("vezes", "times")}`}</em>
        </button>
      ); })}
    </div>
  );
}

const STREETS = 22;
export function Rise({ place, cm, towns, onMove, onNow, onClose }: { place: Place; cm: number; towns: Towns; onMove: (cm: number) => void; onNow: () => void; onClose: () => void }) {
  const s = useSay(), { t, count, metres, span, upTo } = s;
  const step = stepAt(place, cm), over = cm >= place.flood, official = place.steps.some((one) => one.source === "outline"), near = place.streets.filter((one) => one.level <= cm).sort((a, b) => b.level - a.level || Number(b.main) - Number(a.main)), came = place.floods.filter((f) => f.peak >= cm).sort((a, b) => b.peak - a.peak), last = place.hours.at(-1), great = place.floods.length ? Math.max(...place.floods.map((f) => f.peak)) : null, seen = seenOf(place);
  return (
    <>
      <Who place={place} towns={towns} onClose={onClose} line={t("Arraste a régua ou o gráfico para subir o rio.", "Drag the ruler or the chart to raise the river.")}><button type="button" className="quiet" onClick={onNow}>{t("Nível de agora", "Level now")}</button></Who>
      <Scroll>
        <div className="cards town rise">
          <Ruler place={place} cm={cm} name={t("Neste nível", "This level")} onMove={onMove} />
          <Card title={t("Com o rio em", "With the river at")}><dl><Fact label={cm === place.flood ? t("É o nível de inundação", "This is the flood level") : over ? `${metres(cm - place.flood)} ${t("acima da inundação", "above the flood level")}` : `${metres(place.flood - cm)} ${t("abaixo da inundação", "below the flood level")}`} big>{metres(cm)}</Fact>
            {great !== null && great > place.flood && <Way part={(cm - place.flood) / (great - place.flood)} told={t("Da inundação à maior enchente", "From the flood level to the greatest flood")} end={metres(great)} />}
            <div className="pair">
              {last && <Fact label={cm >= last[1] ? t("Acima de agora", "Above the level now") : t("Abaixo de agora", "Below the level now")}>{metres(Math.abs(cm - last[1]))}</Fact>}
              {great !== null && <Fact label={cm <= great ? t("Falta para a maior enchente", "Below the greatest flood") : t("Acima da maior enchente", "Above the greatest flood")}>{metres(Math.abs(great - cm))}</Fact>}
              {!isRelief(place) && over && step && step.hours !== null && <Fact label={t("Desde o nível de inundação", "Since the flood level")}>{span(step.hours)}{step.fastest! < step.hours && <small>{t("na mais rápida", "in the fastest")}, {span(step.fastest!)}</small>}</Fact>}
            </div></dl></Card>
          <Card title={t("Casas alcançadas", "Homes reached")}><dl><Fact label={isRelief(place) ? t("Censo 2022, na água estimada pelo relevo", "2022 Census, on water estimated from the terrain") : step?.homeHigh ? `${t("Mais provável", "Most likely")}: ${count(step.home)}` : `${t("As primeiras, perto de", "The first ones, near")} ${metres(place.flood)}`} big>{step?.homeHigh ? upTo(count(step.homeHigh)) : t("nenhuma", "none")}</Fact>
            <Share part={step?.homeHigh ?? 0} whole={place.steps.at(-1)?.homeHigh ?? 0} told={`${t("do que a água alcança com", "of what the water reaches at")} ${metres(place.steps.at(-1)?.level ?? cm, false)}`} />
            <Others place={place} cm={cm} /></dl></Card>
          <Card title={t("Enchentes que chegaram aqui", "Floods that got this high")} note={`${came.length} ${t("de", "of")} ${place.floods.length}`}>{came.length ? <Floods floods={came.slice(0, 7)} place={place} /> : <p className="hint">{t("Nenhuma do registro chegou a este nível.", "None on record got to this level.")}</p>}</Card>
          <Card title={t("De onde vem esta água", "Where this water comes from")}><p className="hint">{official ? studied(s, place) : source(s, place)}</p>
            <dl className="foot"><div className="pair"><Fact label={t("Estudo oficial", "Official study")}>{official ? t("existe", "yes") : t("não existe", "none")}</Fact>{!official && (isRelief(place) ? <Fact label={t("Corrigida por satélite", "Corrected by satellite")}>{seen.above ? `${seen.above} ${t("cheias", "floods")}` : t("não", "no")}</Fact> : null)}<Fact label={t("Satélites de maio de 2024", "Satellites of May 2024")}>{official || !isRelief(place) || seen.may ? t("conferida", "checked") : t("sem imagem", "no image")}</Fact></div></dl></Card>
          <Card title={t("Conforme o rio sobe", "As the river rises")} note={t("clique num nível", "click a level")}><Levels place={place} cm={cm} onMove={onMove} /></Card>
          <Card title={t("Locais principais", "Key places")} className="spots"><Spots place={place} cm={cm} /></Card>
          {official && <Card title={t("Ruas alcançadas", "Streets reached")} note={near.length > STREETS ? `${near.length}, ${t("das últimas às primeiras", "the last ones first")}` : String(near.length)} className="streets">{near.length ? <ul>{near.slice(0, near.length > STREETS ? STREETS - 1 : STREETS).map((one) => <li key={`${one.name}${one.bridge}`}><span>{one.bridge ? `${t("Acesso da ponte", "Bridge approach")}, ${one.name}` : one.name}</span><em>{metres(one.level, false)}</em></li>)}{near.length > STREETS && <li className="more">{t(`e mais ${near.length - STREETS + 1}, já com água antes`, `and ${near.length - STREETS + 1} more, under water before these`)}</li>}</ul> : <p className="hint">{t("Nenhuma rua com nome é alcançada neste nível.", "No named street is reached at this level.")}</p>}</Card>}
        </div>
      </Scroll>
    </>
  );
}

/** The level that is being tried, over the map: it changes while the river is dragged or climbs by itself. */
export const Climb = ({ place, cm, playing, onPlay }: { place: Place; cm: number; playing: boolean; onPlay: () => void }) => { const { t, metres } = useSay(); return (
  <div className="climb">
    <header><p><strong>{place.name}</strong> {t("com o rio em", "with the river at")}</p><b>{metres(cm)}</b><button type="button" className="play" onClick={onPlay}><Icon name={playing ? "pause" : "play"} />{playing ? t("Pausar", "Pause") : t("Simular a subida", "Simulate the rise")}</button></header>
  </div>
); };
