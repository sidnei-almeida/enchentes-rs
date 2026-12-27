"use client";

import { count, decimal, metres, signed } from "@/lib/format";
import { gradeOf, isFresh, isSpeaking, mostOf, rareOf, share, stepAt, type Grade } from "@/lib/risk";
import type { Gauge, Place } from "@/lib/types";
import { Card, Scroll } from "./ui";

type Rows = { places: Place[]; now: number; onChoose: (slug: string) => void; onLit: (slug: string | null) => void };
/** A row about a town answers like the town on the map does. */
const Town = ({ place, className = "", onChoose, onLit, children }: { place: Place; className?: string; children: React.ReactNode } & Pick<Rows, "onChoose" | "onLit">) => <button type="button" className={className} onClick={() => onChoose(place.slug)} onPointerEnter={() => onLit(place.slug)} onPointerLeave={() => onLit(null)}><span>{place.name}</span>{children}</button>;

const HOUR = 3_600_000;
/** From when on the river can be over its flood level, and until when: a line of time for each place with a warning. */
function Ahead({ places, now, onChoose, onLit }: Rows) {
  const at = (h: number) => `${Math.min(100, Math.max(0, (h / 48) * 100))}%`;
  const rows = places.map((p) => {
    const last = p.hours.at(-1), base = p.forecast ? (p.forecast.hour - now) / HOUR : 0, all = [{ h: 0, cm: last?.[1] ?? 0, high: last?.[1] ?? 0 }, ...(p.forecast?.ahead ?? []).map((a) => ({ h: a.h + base, cm: a.cm, high: a.high }))].filter((a, i) => !i || a.h > 0);
    const over = (key: "cm" | "high") => { const i = all.findIndex((a) => a[key] >= p.flood); if (i < 0) return null; const before = all[i - 1], from = i === 0 ? 0 : before.h + ((p.flood - before[key]) / (all[i][key] - before[key])) * (all[i].h - before.h), j = all.findIndex((a, k) => k > i && a[key] < p.flood); return [from, j < 0 ? all.at(-1)!.h : all[j - 1].h + ((all[j - 1][key] - p.flood) / (all[j - 1][key] - all[j][key])) * (all[j].h - all[j - 1].h)] as const; };
    return { p, can: over("high"), will: over("cm"), end: all.at(-1)!.h };
  }).filter((r) => r.can);
  return (
    <Card title="Quando pode passar da inundação">
      {!rows.length && <p className="hint">Nenhum rio deste filtro passa do nível de inundação na previsão.</p>}
      {rows.length > 0 && <div className="when">
        <p><span /><em>agora<b>24 h</b><b>48 h</b></em></p>
        {rows.slice(0, 7).map(({ p, can, will }) => (
          <Town key={p.slug} place={p} onChoose={onChoose} onLit={onLit}><div><i className="can" style={{ left: at(can![0]), right: `calc(100% - ${at(can![1])})` }} />{will && <i className="will" style={{ left: at(will[0]), right: `calc(100% - ${at(will[1])})` }} />}</div><em>{can![0] < 0.5 ? "agora" : `em ${count(can![0])} h`}</em></Town>
        ))}
      </div>}
      {rows.length > 0 && <p className="lines"><i className="will" />provável<i className="can" />pode</p>}
    </Card>
  );
}

/** How much is left until the flood level, now and with the forecast. */
function Room({ places, now, onChoose, onLit }: Rows) {
  const way = (p: Place, cm: number) => `${Math.min(100, Math.max(1, (share(p, cm) / 1.25) * 100))}%`;
  return (
    <Card title="Quanto falta para inundar">
      {!places.length && <p className="hint">Nenhuma régua com leitura recente. Não dá para dizer que está seguro.</p>}
      <div className="room">
        {places.map((p) => { const last = p.hours.at(-1)?.[1] ?? 0, most = mostOf(p) ?? last, left = p.flood - last; return (
          <Town key={p.slug} place={p} className={gradeOf(p, now)} onChoose={onChoose} onLit={onLit}>
            <div><i className="now" style={{ width: way(p, last) }} />{most > last && <i className="high" style={{ left: way(p, last), width: `calc(${way(p, most)} - ${way(p, last)})` }} />}<u style={{ left: way(p, last) }} /></div>
            <em>{left <= 0 ? `${metres(-left)} acima` : metres(left)}</em>
          </Town>
        ); })}
      </div>
      {places.length > 0 && <p className="lines"><i className="dot" />agora<i className="high" />onde pode chegar<i className="flood" />nível de inundação</p>}
    </Card>
  );
}

/** What the water reaches in the towns with a warning: now, and if the river gets as high as it may. */
function Reached({ places, now, onChoose, onLit }: Rows) {
  const rows = places.flatMap((p) => { const last = isFresh(p, now) ? p.hours.at(-1)![1] : 0, top = Math.max(last, mostOf(p) ?? 0); return top < p.flood || !p.steps.length ? [] : [{ p, is: last >= p.flood ? (stepAt(p, last)?.homeHigh ?? 0) : 0, may: stepAt(p, top)?.homeHigh ?? 0 }]; }).sort((a, b) => b.may - a.may), most = Math.max(10, ...rows.map((r) => r.may));
  return (
    <Card title="Casas e construções ao alcance">
      {!rows.length && <p className="hint">A previsão não leva a água até nenhuma casa nas cidades deste filtro.</p>}
      <div className="reached">{rows.slice(0, 7).map(({ p, is, may }) => <Town key={p.slug} place={p} onChoose={onChoose} onLit={onLit}><div><i className="can" style={{ width: `${(may / most) * 100}%` }} /><i className="will" style={{ width: `${(is / most) * 100}%` }} /></div><em>{count(is)}</em><em className="may">{count(may)}</em></Town>)}</div>
      {rows.length > 0 && <p className="lines"><i className="will" />até, agora<i className="can" />até, no pior da previsão</p>}
    </Card>
  );
}

/** The gauges that move the most, up and down from one line. */
function Moving({ gauges, now }: { gauges: Gauge[]; now: number }) {
  const all = gauges.filter((g) => isSpeaking(g, now) && g.speed !== null), up = all.filter((g) => g.speed! >= 1.5), low = all.filter((g) => g.speed! <= -1.5), still = all.length - up.length - low.length;
  const shown = [...[...up].sort((a, b) => b.speed! - a.speed!).slice(0, 4), ...[...low].sort((a, b) => a.speed! - b.speed!).slice(0, 2).reverse()], most = Math.max(5, ...shown.map((g) => Math.abs(g.speed!)));
  return (
    <Card title="Rios subindo e baixando agora">
      <p className="three"><span><b>{up.length}</b>subindo</span><span><b>{still}</b>parados</span><span><b>{low.length}</b>baixando</span></p>
      <div className="moving">
        {shown.map((g) => <div key={g.code} className={g.speed! > 0 ? "up" : "down"}><span>{g.town}</span><div><i style={{ width: `${(Math.abs(g.speed!) / most) * 50}%` }} /></div><em>{g.speed! > 0 ? "+" : "−"}{count(Math.abs(g.speed!))} cm/h</em></div>)}
      </div>
    </Card>
  );
}

function Rain({ places, onChoose, onLit }: Omit<Rows, "now">) {
  const wet = places.filter((p) => (p.rain24 ?? 0) >= 1).sort((a, b) => b.rain24! - a.rain24!), one = wet.filter((p, i) => wet.findIndex((q) => q.gauge === p.gauge) === i).slice(0, 8), most = Math.max(20, ...one.map((p) => p.rain24!));
  return (
    <Card title="Chuva nas últimas 24 horas">
      {one.length === 0 ? <p className="hint">Nenhuma destas réguas mediu chuva.</p> : <div className="rain">{one.map((p) => <Town key={p.slug} place={p} onChoose={onChoose} onLit={onLit}><div><i style={{ width: `${(p.rain24! / most) * 100}%` }} /></div><em>{decimal(p.rain24!)} mm</em></Town>)}</div>}
    </Card>
  );
}

/** Most gauges have no official flood level: they are told against their own past, from a common day to their record. */
function Rare({ gauges, now }: { gauges: Gauge[]; now: number }) {
  const all = gauges.filter((g) => isSpeaking(g, now) && g.marks), way = (g: Gauge) => (g.last![1] - g.marks![0]) / Math.max(1, g.marks![3] - g.marks![0]), high = all.filter((g) => rareOf(g) === 2).sort((a, b) => way(b) - way(a)), once = high.filter((g, i) => high.findIndex((h) => h.town === g.town) === i);
  return (
    <Card title="Mais altos que o comum" note={`${high.length} de ${all.length} réguas`}>
      {!high.length && <p className="hint">Nenhuma régua está acima de 99% das leituras dela.</p>}
      <div className="rare">{once.slice(0, 7).map((g) => <div key={g.code}><span>{g.town}</span><div><i style={{ width: `${Math.min(100, way(g) * 100)}%` }} /></div><em>{signed(g.last![1] - g.marks![0])}</em></div>)}</div>
      {high.length > 0 && <p className="lines"><i className="wet" />acima do comum<i className="end" />recorde da régua</p>}
    </Card>
  );
}

/** Nothing chosen: the state, or the river of the filter, in cards that are all in sight. */
export function Overview({ places, gauges, now, onChoose, onLit }: Rows & { gauges: Gauge[] }) {
  const near = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0)), known = places.filter((p) => isFresh(p, now)).sort((a, b) => near(b) - near(a)), once = known.filter((p, i) => known.findIndex((q) => q.gauge === p.gauge) === i), hot: Grade[] = ["flood", "alarm", "attention"], own = { now, onChoose, onLit };
  return (
    <Scroll>
      <div className="cards state">
        <Ahead places={once.filter((p) => hot.includes(gradeOf(p, now)))} {...own} />
        <Room places={once.slice(0, 8)} {...own} />
        <Reached places={places.filter((p) => hot.includes(gradeOf(p, now)))} {...own} />
        <Moving gauges={gauges} now={now} />
        <Rain places={places} onChoose={onChoose} onLit={onLit} />
        <Rare gauges={gauges} now={now} />
      </div>
    </Scroll>
  );
}
