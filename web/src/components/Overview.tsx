"use client";

import { count, decimal, metres } from "@/lib/format";
import { gradeOf, GRADES, hoursOf, isFresh, isSpeaking, MEANS, mostOf, NAMES, share, type Grade } from "@/lib/risk";
import type { Gauge, Place } from "@/lib/types";
import { Badge } from "./Mark";
import { Scroll } from "./ui";

/** All the places in one line, from the worst: how much of the state has a warning. */
export function Tally({ grades }: { grades: Grade[] }) {
  const some = GRADES.map((g) => ({ g, n: grades.filter((one) => one === g).length })).filter((s) => s.n);
  return (
    <div className="tally">
      <div>{some.map(({ g, n }) => <i key={g} className={g} style={{ flexGrow: n }} />)}</div>
      <p>{some.map(({ g, n }) => <span key={g} className={g}><b>{n}</b> {NAMES[g].toLowerCase()}</span>)}</p>
    </div>
  );
}

const HOUR = 3_600_000;
/** From when on the river can be over its flood level, and until when: a line of time for each place with a warning. */
function Ahead({ places, now, onChoose }: { places: Place[]; now: number; onChoose: (slug: string) => void }) {
  const at = (h: number) => `${Math.min(100, Math.max(0, (h / 48) * 100))}%`;
  const rows = places.map((p) => {
    const last = p.hours.at(-1), base = p.forecast ? (p.forecast.hour - now) / HOUR : 0, all = [{ h: 0, cm: last?.[1] ?? 0, high: last?.[1] ?? 0 }, ...(p.forecast?.ahead ?? []).map((a) => ({ h: a.h + base, cm: a.cm, high: a.high }))].filter((a, i) => !i || a.h > 0);
    const over = (key: "cm" | "high") => { const i = all.findIndex((a) => a[key] >= p.flood); if (i < 0) return null; const before = all[i - 1], from = i === 0 ? 0 : before.h + ((p.flood - before[key]) / (all[i][key] - before[key])) * (all[i].h - before.h), j = all.findIndex((a, k) => k > i && a[key] < p.flood); return [from, j < 0 ? all.at(-1)!.h : all[j - 1].h + ((all[j - 1][key] - p.flood) / (all[j - 1][key] - all[j][key])) * (all[j].h - all[j - 1].h)] as const; };
    return { p, can: over("high"), will: over("cm"), end: all.at(-1)!.h };
  }).filter((r) => r.can);
  if (!rows.length) return null;
  return (
    <section className="chart"><h3>Quando o rio pode ficar acima da inundação</h3>
      <div className="when">
        {rows.slice(0, 9).map(({ p, can, will }) => (
          <button key={p.slug} type="button" onClick={() => onChoose(p.slug)}><span>{p.name}</span><div><i className="can" style={{ left: at(can![0]), right: `calc(100% - ${at(can![1])})` }} />{will && <i className="will" style={{ left: at(will[0]), right: `calc(100% - ${at(will[1])})` }} />}</div></button>
        ))}
        <p><span /><em>agora<b>12 h</b><b>24 h</b><b>36 h</b><b>48 h</b></em></p>
      </div>
      <p className="lines"><i className="will" />provável<i className="can" />pode</p>
    </section>
  );
}

/** How much is left until the flood level, now and with the forecast. */
function Room({ places, now, onChoose }: { places: Place[]; now: number; onChoose: (slug: string) => void }) {
  const way = (p: Place, cm: number) => `${Math.min(100, Math.max(1, (share(p, cm) / 1.25) * 100))}%`;
  return (
    <section className="chart"><h3>Quanto falta para inundar</h3>
      {!places.length && <p className="hint">Nenhuma régua com leitura recente. Não dá para dizer que está seguro.</p>}
      <div className="room">
        {places.map((p) => { const last = p.hours.at(-1)?.[1] ?? 0, most = mostOf(p) ?? last, left = p.flood - last; return (
          <button key={p.slug} type="button" className={gradeOf(p, now)} onClick={() => onChoose(p.slug)}>
            <span>{p.name}</span>
            <div><i className="high" style={{ width: way(p, Math.max(most, last)) }} /><i className="now" style={{ width: way(p, last) }} /></div>
            <em>{left <= 0 ? `${metres(-left)} acima` : metres(left)}</em>
          </button>
        ); })}
      </div>
      {places.length > 0 && <p className="lines"><i className="came" />agora<i className="fan" />onde pode chegar<i className="flood" />nível de inundação</p>}
    </section>
  );
}

/** The gauges that move the most, up and down from one line. */
function Moving({ gauges, now }: { gauges: Gauge[]; now: number }) {
  const all = gauges.filter((g) => isSpeaking(g, now) && g.speed !== null), up = all.filter((g) => g.speed! >= 1.5), low = all.filter((g) => g.speed! <= -1.5), still = all.length - up.length - low.length;
  const shown = [...[...up].sort((a, b) => b.speed! - a.speed!).slice(0, 6), ...[...low].sort((a, b) => a.speed! - b.speed!).slice(0, 3).reverse()], most = Math.max(5, ...shown.map((g) => Math.abs(g.speed!)));
  if (!all.length) return null;
  return (
    <section className="chart"><h3>Rios subindo e baixando agora</h3>
      <div className="split"><i className="up" style={{ flexGrow: up.length }} /><i style={{ flexGrow: still }} /><i className="down" style={{ flexGrow: low.length }} /></div>
      <p className="three"><span><b>{up.length}</b> subindo</span><span><b>{still}</b> parados</span><span><b>{low.length}</b> baixando</span></p>
      <div className="moving">
        {shown.map((g) => <div key={g.code} className={g.speed! > 0 ? "up" : "down"}><span>{g.town}<small>{g.river}</small></span><div><i style={{ width: `${(Math.abs(g.speed!) / most) * 50}%` }} /></div><em>{g.speed! > 0 ? "+" : "−"}{count(Math.abs(g.speed!))} cm/h</em></div>)}
      </div>
    </section>
  );
}

function Rain({ places, onChoose }: { places: Place[]; onChoose: (slug: string) => void }) {
  const wet = places.filter((p) => (p.rain24 ?? 0) >= 1).sort((a, b) => b.rain24! - a.rain24!), one = wet.filter((p, i) => wet.findIndex((q) => q.gauge === p.gauge) === i).slice(0, 8), most = Math.max(20, ...one.map((p) => p.rain24!));
  return (
    <section className="chart"><h3>Chuva nas últimas 24 horas</h3>
      {one.length === 0 ? <p className="hint">Nenhuma destas réguas mediu chuva.</p> : <div className="rain">{one.map((p) => <button key={p.slug} type="button" onClick={() => onChoose(p.slug)}><span>{p.name}</span><div><i style={{ width: `${(p.rain24! / most) * 100}%` }} /></div><em>{decimal(p.rain24!)} mm</em></button>)}</div>}
    </section>
  );
}

/** Nothing chosen: the state in charts. The warnings themselves are on the map and at the top of the list. */
export function Overview({ places, gauges, now, onChoose }: { places: Place[]; gauges: Gauge[]; now: number; onChoose: (slug: string) => void }) {
  const near = (p: Place) => share(p, Math.max(mostOf(p) ?? 0, p.hours.at(-1)?.[1] ?? 0)), known = places.filter((p) => isFresh(p, now)).sort((a, b) => near(b) - near(a)), once = known.filter((p, i) => known.findIndex((q) => q.gauge === p.gauge) === i);
  return (
    <Scroll>
      <Ahead places={once.filter((p) => ["flood", "alarm", "attention"].includes(gradeOf(p, now)))} now={now} onChoose={onChoose} />
      <Room places={once.slice(0, 8)} now={now} onChoose={onChoose} />
      <Moving gauges={gauges} now={now} />
      <Rain places={places} onChoose={onChoose} />
      <section className="chart"><h3>O que cada aviso quer dizer</h3>
        <ul className="legend">{GRADES.map((g) => <li key={g}><Badge grade={g} /><p>{MEANS[g]}</p></li>)}</ul>
        <p className="hint">Este painel é um apoio para quem acompanha o rio, com previsão de até {Math.max(...places.map(hoursOf))} horas. Uma pessoa confere os dados antes de agir. Em emergência, ligue 199.</p>
      </section>
    </Scroll>
  );
}
