"use client";

import { useState } from "react";
import { count, decimal, metres, span } from "@/lib/format";
import { middle, proofOf, SAID, tried, triesOf, USEFUL, type Proof, type Said, type Try } from "@/lib/proof";
import { NAMES } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Sign } from "./Mark";
import { shortName, type Old } from "./OldFloods";
import { Card, Fact, Scroll } from "./ui";
import { Who, type Towns } from "./Who";

const floods = (n: number) => `${count(n)} ${n === 1 ? "enchente" : "enchentes"}`, article = (by: Said) => (by === "alarm" ? "o alarme" : by === "attention" ? "a atenção" : "a observação");
const short = (hours: number) => `${count(Math.round(hours))} h`;
type Order = "river" | "hours" | "missed" | "false";
type Row = { place: Place; proof: Proof; tries: Try[] };
const BY: Record<Order, (a: Row, b: Row) => number> = {
  river: () => 0, hours: (a, b) => (a.proof.hours ?? 99) - (b.proof.hours ?? 99),
  missed: (a, b) => a.proof.warned / a.proof.floods - b.proof.warned / b.proof.floods || b.proof.floods - a.proof.floods, false: (a, b) => b.proof.falsePerYear - a.proof.falsePerYear,
};

/** Every flood of the past on the hour of its warning, place by place: the further from the red line, the more time there was. */
function Leads({ rows, order, chosen, onOrder, onChoose, onLit }: { rows: Row[]; order: Order; chosen: string | null; onOrder: (order: Order) => void; onChoose: (slug: string) => void; onLit: (slug: string | null) => void }) {
  const long = Math.max(...rows.flatMap((r) => r.tries.map((t) => t.hours ?? 0))) > 24 ? 48 : 24, x = (hours: number) => `${(Math.min(long, hours) / long) * 100}%`;
  // With few places there is room for each flood to have its own line, from the oldest to the last one.
  const total = rows.reduce((n, r) => n + Math.max(2, r.tries.length), 0), fine = rows.length <= 8 && total <= 100;
  const Head = ({ by, children }: { by: Order; children: React.ReactNode }) => <button type="button" aria-pressed={order === by} onClick={() => onOrder(by)}>{children}</button>;
  return (
    <div className={`leads ${fine ? "fine" : ""}`} style={{ "--rows": rows.length, "--lines": total } as React.CSSProperties}>
      <div className="lead top">{Head({ by: "river", children: "Lugar, rio abaixo" })}<div className="run">{[0, 12, 24, 36, 48].filter((h) => h <= long).map((h) => <s key={h} style={{ left: x(h) }}>{h === 0 ? "inundação" : h === long ? `${h} h antes` : `${h} h`}</s>)}</div>{Head({ by: "missed", children: "Avisadas" })}{Head({ by: "hours", children: "Costuma vir" })}{Head({ by: "false", children: "Falsos por ano" })}</div>
      <div className="lead-rows" style={fine ? { gridTemplateRows: rows.map((r) => `minmax(2rem, ${Math.max(2, r.tries.length)}fr)`).join(" ") } : undefined}>
        {rows.map(({ place, proof, tries }, i) => {
          const at = new Map<number, Try[]>(); for (const t of tries) if (t.hours !== null) at.set(t.hours, [...(at.get(t.hours) ?? []), t]);
          return (
            <button key={place.slug} type="button" className="lead" style={{ "--i": i } as React.CSSProperties} aria-pressed={place.slug === chosen} aria-label={`${place.name}: ${proof.warned} de ${proof.floods} avisadas`} onClick={() => onChoose(place.slug)} onPointerEnter={() => onLit(place.slug)} onPointerLeave={() => onLit(null)}>
              <span>{place.name}<small>{place.river}</small></span>
              {fine && tries.some((t) => t.hours !== null) ? <span className="run">{tries.map((t, k) => { const top = `${((k + 0.5) / tries.length) * 100}%`, end = x(t.hours!); return <span key={t.flood.start} className={t.good ? "" : "late"}><i style={{ top, width: end }} /><u style={{ top, left: end, "--n": 1 } as React.CSSProperties} />{total <= 64 && <small className={t.hours! > long * 0.8 ? "back" : ""} style={{ top, left: end }}>{shortName(t.flood.top)}</small>}</span>; })}</span> : <span className="run">
                {proof.hours !== null && <i style={{ width: x(proof.hours) }} />}
                {fine && proof.hours !== null && <small style={{ left: x(proof.hours) }}>só o total foi guardado</small>}
                {[...at].map(([hours, some]) => <u key={hours} className={hours < USEFUL ? "late" : ""} style={{ left: x(hours), "--n": Math.sqrt(some.length) } as React.CSSProperties}><span className={`tip ${hours > long * 0.6 ? "back" : ""} ${i > rows.length - 5 && rows.length > 6 ? "above" : ""}`}><b>{hours < 1 ? "Sem aviso antes" : `${span(hours)} antes`}</b>{some.slice(-6).map((t) => <em key={t.flood.start}>{shortName(t.flood.top)}<b>{metres(t.flood.peak)}</b></em>)}{some.length > 6 && <em>e mais {some.length - 6}</em>}</span></u>)}
              </span>}
              <em className={proof.warned < proof.floods ? "late" : ""}>{proof.warned} de {proof.floods}</em><em>{proof.hours === null ? "" : short(proof.hours)}</em><em>{decimal(proof.falsePerYear)}</em>
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** One dot for each flood that was tried, year by year. */
function Years({ tries }: { tries: Try[] }) {
  const by = new Map<number, Try[]>(); for (const t of [...tries].sort((a, b) => a.flood.top - b.flood.top)) { const y = new Date(t.flood.top).getFullYear(); by.set(y, [...(by.get(y) ?? []), t]); }
  return <div className="years">{[...by].sort((a, b) => a[0] - b[0]).map(([year, some]) => { const good = some.filter((t) => t.good); return <div key={year}><span>{year}</span><p aria-hidden>{[...good, ...some.filter((t) => !t.good)].map((t) => <u key={`${t.place.slug}${t.flood.start}`} className={t.good ? "" : "late"} />)}</p><em>{good.length} de {some.length}</em></div>; })}</div>;
}

const SPANS: [number, number, string][] = [[0, 3, "menos de 3 h"], [3, 6, "3 a 6 h"], [6, 12, "6 a 12 h"], [12, 24, "12 a 24 h"], [24, 48, "1 a 2 dias"], [48, Infinity, "2 dias"]];
function Spans({ tries }: { tries: Try[] }) {
  const each = SPANS.map(([from, to]) => tries.filter((t) => t.hours !== null && t.hours >= from && t.hours < to).length), most = Math.max(1, ...each);
  return <div className="levels short spans">{SPANS.map(([from, , name], i) => <p key={from} className={from ? "" : "late"}><span>{name}</span><i className="thread"><i style={{ width: `${(each[i] / most) * 100}%` }} /></i><em>{each[i]}</em></p>)}</div>;
}

type Go = { onFlood: (o: Old) => void; onLit: (slug: string | null) => void };
/** The floods with the least time to act, and the way into the film of each. */
function Least({ tries, places, onFlood, onLit }: { tries: Try[]; places: Place[] } & Go) {
  const some = tries.filter((t) => t.hours !== null).sort((a, b) => a.hours! - b.hours! || b.flood.peak - b.place.flood - (a.flood.peak - a.place.flood)).slice(0, 20), most = Math.max(12, ...some.map((t) => t.hours!));
  const named = (p: Place) => places.filter((q) => q.gauge === p.gauge).map((q) => q.name).join(" e ");
  return <div className="levels olds least" style={{ "--rows": some.length } as React.CSSProperties}>{some.map((t) => <button key={`${t.place.slug}${t.flood.start}`} type="button" className={t.good ? "" : "late"} onClick={() => onFlood(t)} onPointerEnter={() => onLit(t.place.slug)} onPointerLeave={() => onLit(null)}><span>{named(t.place)}</span><time>{shortName(t.flood.top)}</time><div className="thread"><i style={{ width: `${Math.max(1, (t.hours! / most) * 100)}%` }} /></div><em>{t.hours! < 1 ? "sem aviso" : short(t.hours!)}</em></button>)}</div>;
}

/** How the warnings did: the chart of all the places, and beside it the years, the worst cases and the false ones, or a town by itself. */
export function Scores({ places, where, chosen, towns, onChoose, onFlood, onLit }: { places: Place[]; /** The river of the filter. */ where: string | null; chosen: Place | null; towns: Towns; onChoose: (slug: string | null) => void } & Go) {
  const [asked, setBy] = useState<Said>("alarm"), [order, setOrder] = useState<Order>("river"), has = (w: Said) => places.some((p) => p.scores[w]), by = has(asked) ? asked : "alarm";
  const rows = places.flatMap((place): Row[] => { const proof = proofOf(place, by); return proof ? [{ place, proof, tries: triesOf(place, by) }] : []; }).sort(BY[order]), all = tried(places, by), from = new Date(Math.min(...all.map((t) => t.flood.top))).getFullYear(), to = new Date(Math.max(...all.map((t) => t.flood.top))).getFullYear();
  const wrong = [...rows].sort(BY.false).filter((r, i, a) => a.findIndex((q) => q.place.gauge === r.place.gauge) === i).slice(0, 12), noisy = Math.max(0.1, ...wrong.map((r) => r.proof.falsePerYear));
  const mine = chosen && proofOf(chosen, by), own = chosen ? triesOf(chosen, by) : [], timed = own.flatMap((t) => (t.hours === null ? [] : [t.hours])), record = chosen ? [...chosen.floods].reverse() : [], reach = Math.max(12, ...timed), wide = chosen && SAID.some((w) => (proofOf(chosen, w)?.hours ?? 0) > 24) ? 48 : 24;
  return (
    <section className="stage scores">
      <div className="scene">
        <div className="tabs" role="group" aria-label="Aviso">
          {SAID.map((w) => { const some = tried(places, w), hours = middle(some.flatMap((t) => (t.hours === null ? [] : [t.hours]))); return (
            <button key={w} type="button" className={w} aria-pressed={w === by} disabled={!has(w)} onClick={() => setBy(w)}><span><Sign grade={w} />{NAMES[w]}</span><b>{some.length ? <>{some.filter((t) => t.good).length}<small>de {some.length}</small></> : "não há"}</b><em>{hours === null ? "neste rio" : `costuma vir ${short(hours)} antes`}</em></button>
          ); })}
        </div>
        <Scroll><Leads rows={rows} order={order} chosen={chosen?.slug ?? null} onOrder={setOrder} onChoose={onChoose} onLit={onLit} /></Scroll>
      </div>
      <aside className="side">
        {chosen ? <Who place={chosen} towns={towns} onClose={() => onChoose(null)} line={mine ? `${floods(mine.floods)} ${mine.floods === 1 ? "testada" : "testadas"} das ${chosen.floods.length} do registro. Escolha uma para ver a água chegar.` : "Os avisos daqui ainda não foram testados."} />
          : <header className="who"><h2>Quanto os avisos acertam<small>{where ?? "Rio Grande do Sul"}</small></h2><p>{all.length ? `${floods(all.length)} de ${from} a ${to}. Cada ano foi previsto só com o que veio antes dele.` : "Nenhuma enchente testada aqui."}</p></header>}
        <Scroll>
          {chosen ? (
            <div className="cards proof-of">
              <Card title="Cada enchente" note={`${article(by)} veio`} className="tall">
                <div className="levels olds least" style={{ "--rows": record.length } as React.CSSProperties}>{record.map((f) => { const t = own.find((o) => o.flood === f), late = t && !t.good; return <button key={f.start} type="button" className={!t ? "out" : late ? "late" : ""} onClick={() => onFlood({ place: chosen, flood: f })}><span>{shortName(f.top)}</span><time>{metres(f.peak)}</time><div className="thread">{t && t.hours !== null && <i style={{ width: `${Math.max(1, (t.hours / reach) * 100)}%` }} />}</div><em>{!t ? (towns.grades[chosen.slug] === "flood" && f === chosen.floods.at(-1) ? "agora" : "sem teste") : t.hours === null ? "avisada" : t.hours < 1 ? "sem aviso" : `${short(t.hours)} antes`}</em></button>; })}</div>
              </Card>
              <Card title={`${NAMES[by]} em ${chosen.name}`}>
                {mine ? <><dl className="pair"><Fact label="Avisadas com 3 horas ou mais" big>{mine.warned} de {mine.floods}</Fact></dl><dl className="pair four"><Fact label="Costuma vir">{mine.hours === null ? "sem conta" : `${short(mine.hours)} antes`}</Fact><Fact label="A menor antecedência">{timed.length ? short(Math.min(...timed)) : "sem conta"}</Fact><Fact label="Avisos falsos">{decimal(mine.falsePerYear)} por ano</Fact><Fact label="Inunda em">{metres(chosen.flood)}</Fact></dl></> : <p className="hint">Este aviso não existe aqui.</p>}
              </Card>
              <Card title="Os avisos daqui" note="antes da inundação">
                <div className="early">{SAID.map((w) => { const p = proofOf(chosen, w); return p && <div key={w} className={w}><span>{NAMES[w]}, {p.warned} de {p.floods}</span><em>{p.hours === null ? "" : `${short(p.hours)} antes`}</em><div className="thread"><i style={{ width: `${Math.min(100, ((p.hours ?? 0) / wide) * 100)}%` }} /></div></div>; })}</div>
              </Card>
              <Card title="Com quanto tempo" note="enchentes"><Spans tries={own} /></Card>
              <Card title="Quanto isso prova" className="last">
                <p className="hint">{(mine?.floods ?? 0) <= 2 ? "Pouco: com uma ou duas enchentes testadas, acertar todas ainda pode ser sorte." : (mine?.floods ?? 0) < 8 ? "Alguma coisa: são poucas enchentes, e a próxima pode ser diferente." : "Bastante para uma régua só, mas a próxima enchente pode ser diferente de todas estas."}</p>
                {record.length > own.length && <p className="hint">Sem teste são as de antes de haver história para prever, ou em que a régua falhou.</p>}
              </Card>
            </div>
          ) : (
            <div className="cards proof">
              <Card title="Ano a ano" note={`com ${article(by).slice(2)} a tempo`}><Years tries={all} /><p className="hint">Cada ponto é uma enchente. Em vermelho, o aviso veio com menos de 3 horas.</p></Card>
              <Card title="Com quanto tempo" note="enchentes"><Spans tries={all} /></Card>
              <Card title="Menos tempo para agir" note={`${article(by)} veio antes`} className="tall"><Least tries={all} places={places} onFlood={onFlood} onLit={onLit} /></Card>
              <Card title="Onde mais avisa à toa" note="falsos por ano">
                <div className="levels ranks">{wrong.map((r) => <button key={r.place.slug} type="button" onClick={() => onChoose(r.place.slug)} onPointerEnter={() => onLit(r.place.slug)} onPointerLeave={() => onLit(null)}><span>{r.place.name}</span><div className="thread"><i style={{ width: `${(r.proof.falsePerYear / noisy) * 100}%` }} /></div><em>{decimal(r.proof.falsePerYear)}</em></button>)}</div>
              </Card>
              <Card title="O que isso prova"><p className="hint">São enchentes passadas. Ao vivo, a previsão só roda desde 26 de dezembro de 2026.</p><p className="hint">Onde houve uma ou duas enchentes, acertar todas ainda prova pouco.</p><p className="hint">Nos rios lentos, o nível passou do “pode chegar a” em cerca de 2 de cada 10 vezes: ele não é o pior caso.</p></Card>
            </div>
          )}
        </Scroll>
      </aside>
    </section>
  );
}
