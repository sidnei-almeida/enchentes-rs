"use client";

import { useState } from "react";

import { middle, proofOf, SAID, tried, triesOf, USEFUL, type Proof, type Said, type Try } from "@/lib/proof";
import { namesOf } from "@/lib/risk";
import type { Say } from "@/lib/say";
import type { Place } from "@/lib/types";
import { Sign } from "./Mark";
import type { Old } from "./OldFloods";
import { useSay } from "./Say";
import { Card, Fact, Scroll } from "./ui";
import { Who, type Towns } from "./Who";

const ofThe = (by: Said) => ({ alarm: "o alarme", attention: "a atenção", observation: "a observação" })[by];
const brief = (s: Say, hours: number) => `${s.count(Math.round(hours))} h`;
type Order = "river" | "hours" | "missed" | "false";
type Row = { place: Place; proof: Proof; tries: Try[] };
const BY: Record<Order, (a: Row, b: Row) => number> = {
  river: () => 0, hours: (a, b) => (a.proof.hours ?? 99) - (b.proof.hours ?? 99),
  missed: (a, b) => a.proof.warned / a.proof.floods - b.proof.warned / b.proof.floods || b.proof.floods - a.proof.floods, false: (a, b) => b.proof.falsePerYear - a.proof.falsePerYear,
};

/** Every flood of the past on the hour of its warning, place by place: the further from the red line, the more time there was. */
function Leads({ rows, order, chosen, onOrder, onChoose, onLit }: { rows: Row[]; order: Order; chosen: string | null; onOrder: (order: Order) => void; onChoose: (slug: string) => void; onLit: (slug: string | null) => void }) {
  const s = useSay(), { t: tr, decimal, metres, monthShort, span } = s, long = Math.max(...rows.flatMap((r) => r.tries.map((t) => t.hours ?? 0))) > 24 ? 48 : 24, x = (hours: number) => `${(Math.min(long, hours) / long) * 100}%`;
  // With few places there is room for each flood to have its own line, from the oldest to the last one.
  const total = rows.reduce((n, r) => n + Math.max(2, r.tries.length), 0), fine = rows.length <= 8 && total <= 100;
  const Head = ({ by, children }: { by: Order; children: React.ReactNode }) => <button type="button" aria-pressed={order === by} onClick={() => onOrder(by)}>{children}</button>;
  return (
    <div className={`leads ${fine ? "fine" : ""}`} style={{ "--rows": rows.length, "--lines": total } as React.CSSProperties}>
      <div className="lead top">{Head({ by: "river", children: tr("Lugar, rio abaixo", "Place, downriver") })}<div className="run">{[0, 12, 24, 36, 48].filter((h) => h <= long).map((h) => <s key={h} style={{ left: x(h) }}>{h === 0 ? tr("inundação", "flood") : h === long ? `${h} h ${tr("antes", "before")}` : `${h} h`}</s>)}</div>{Head({ by: "missed", children: tr("Avisadas", "Warned") })}{Head({ by: "hours", children: tr("Costuma vir", "Usual lead") })}{Head({ by: "false", children: tr("Falsos por ano", "False a year") })}</div>
      <div className="lead-rows" style={fine ? { gridTemplateRows: rows.map((r) => `minmax(2rem, ${Math.max(2, r.tries.length)}fr)`).join(" ") } : undefined}>
        {rows.map(({ place, proof, tries }, i) => {
          const at = new Map<number, Try[]>(); for (const t of tries) if (t.hours !== null) at.set(t.hours, [...(at.get(t.hours) ?? []), t]);
          return (
            <button key={place.slug} type="button" className="lead" aria-pressed={place.slug === chosen} aria-label={`${place.name}: ${proof.warned} ${tr("de", "of")} ${proof.floods} ${tr("avisadas", "warned")}`} onClick={() => onChoose(place.slug)} onPointerEnter={() => onLit(place.slug)} onPointerLeave={() => onLit(null)}>
              <span>{place.name}<small>{s.riverOf(place.river)}</small></span>
              {fine && tries.some((t) => t.hours !== null) ? <span className="run">{tries.map((t, k) => { const top = `${((k + 0.5) / tries.length) * 100}%`, end = x(t.hours!); return <span key={t.flood.start} className={t.good ? "" : "late"}><i style={{ top, width: end }} /><u style={{ top, left: end, "--n": 1 } as React.CSSProperties} />{total <= 64 && <small className={t.hours! > long * 0.8 ? "back" : ""} style={{ top, left: end }}>{monthShort(t.flood.top)}</small>}</span>; })}</span> : <span className="run">
                {proof.hours !== null && <i style={{ width: x(proof.hours) }} />}
                {fine && proof.hours !== null && <small style={{ left: x(proof.hours) }}>{tr("só o total foi guardado", "only the total was kept")}</small>}
                {[...at].map(([hours, some]) => <u key={hours} className={hours < USEFUL ? "late" : ""} style={{ left: x(hours), "--n": Math.sqrt(some.length) } as React.CSSProperties}><span className={`tip ${hours > long * 0.6 ? "back" : ""} ${i > rows.length - 5 && rows.length > 6 ? "above" : ""}`}><b>{hours < 1 ? tr("Sem aviso antes", "No warning before") : `${span(hours)} ${tr("antes", "before")}`}</b>{some.slice(-6).map((t) => <em key={t.flood.start}>{monthShort(t.flood.top)}<b>{metres(t.flood.peak)}</b></em>)}{some.length > 6 && <em>{tr(`e mais ${some.length - 6}`, `and ${some.length - 6} more`)}</em>}</span></u>)}
              </span>}
              <em className={proof.warned < proof.floods ? "late" : ""}>{proof.warned} {tr("de", "of")} {proof.floods}</em><em>{proof.hours === null ? "" : brief(s, proof.hours)}</em><em>{decimal(proof.falsePerYear)}</em>
            </button>
          );
        })}
      </div>
    </div>
  );
}

/** One dot for each flood that was tried, year by year. */
function Years({ tries }: { tries: Try[] }) {
  const say = useSay(), by = new Map<number, Try[]>(); for (const t of [...tries].sort((a, b) => a.flood.top - b.flood.top)) { const y = new Date(t.flood.top).getFullYear(); by.set(y, [...(by.get(y) ?? []), t]); }
  return <div className="years">{[...by].sort((a, b) => a[0] - b[0]).map(([year, some]) => { const good = some.filter((t) => t.good); return <div key={year}><span>{year}</span><p aria-hidden>{[...good, ...some.filter((t) => !t.good)].map((t) => <u key={`${t.place.slug}${t.flood.start}`} className={t.good ? "" : "late"} />)}</p><em>{good.length} {say.t("de", "of")} {some.length}</em></div>; })}</div>;
}

const SPANS: [number, number, string, string][] = [[0, 3, "menos de 3 h", "less than 3 h"], [3, 6, "3 a 6 h", "3 to 6 h"], [6, 12, "6 a 12 h", "6 to 12 h"], [12, 24, "12 a 24 h", "12 to 24 h"], [24, 48, "1 a 2 dias", "1 to 2 days"], [48, Infinity, "2 dias", "2 days"]];
function Spans({ tries }: { tries: Try[] }) {
  const say = useSay(), each = SPANS.map(([from, to]) => tries.filter((t) => t.hours !== null && t.hours >= from && t.hours < to).length), most = Math.max(1, ...each);
  return <div className="levels short spans">{SPANS.map(([from, , inPt, inEn], i) => <p key={from} className={from ? "" : "late"}><span>{say.t(inPt, inEn)}</span><i className="thread"><i style={{ width: `${(each[i] / most) * 100}%` }} /></i><em>{each[i]}</em></p>)}</div>;
}

type Go = { onFlood: (o: Old) => void; onLit: (slug: string | null) => void };
/** The floods with the least time to act, and the way into the film of each. */
function Least({ tries, places, onFlood, onLit }: { tries: Try[]; places: Place[] } & Go) {
  const s = useSay(), { monthShort } = s, some = tries.filter((t) => t.hours !== null).sort((a, b) => a.hours! - b.hours! || b.flood.peak - b.place.flood - (a.flood.peak - a.place.flood)).slice(0, 20), most = Math.max(12, ...some.map((t) => t.hours!));
  const named = (p: Place) => places.filter((q) => q.gauge === p.gauge).map((q) => q.name).join(s.t(" e ", " and "));
  return <div className="levels olds least" style={{ "--rows": some.length } as React.CSSProperties}>{some.map((t) => <button key={`${t.place.slug}${t.flood.start}`} type="button" className={t.good ? "" : "late"} onClick={() => onFlood(t)} onPointerEnter={() => onLit(t.place.slug)} onPointerLeave={() => onLit(null)}><span>{named(t.place)}</span><time>{monthShort(t.flood.top)}</time><div className="thread"><i style={{ width: `${Math.max(1, (t.hours! / most) * 100)}%` }} /></div><em>{t.hours! < 1 ? s.t("sem aviso", "no warning") : brief(s, t.hours!)}</em></button>)}</div>;
}

/** How the warnings did: the chart of all the places, and beside it the years, the worst cases and the false ones, or a town by itself. */
export function Scores({ places, where, chosen, towns, onChoose, onFlood, onLit }: { places: Place[]; /** The river of the filter. */ where: string | null; chosen: Place | null; towns: Towns; onChoose: (slug: string | null) => void } & Go) {
  const s = useSay(), { t: tr, count, decimal, floods, metres, monthShort } = s, names = namesOf(s), short = (hours: number) => brief(s, hours);
  const [asked, setBy] = useState<Said>("alarm"), [order, setOrder] = useState<Order>("river"), has = (w: Said) => places.some((p) => p.scores[w]), by = has(asked) ? asked : "alarm";
  const rows = places.flatMap((place): Row[] => { const proof = proofOf(place, by); return proof ? [{ place, proof, tries: triesOf(place, by) }] : []; }).sort(BY[order]), all = tried(places, by), from = new Date(Math.min(...all.map((t) => t.flood.top))).getFullYear(), to = new Date(Math.max(...all.map((t) => t.flood.top))).getFullYear();
  const wrong = [...rows].sort(BY.false).filter((r, i, a) => a.findIndex((q) => q.place.gauge === r.place.gauge) === i).slice(0, 12), noisy = Math.max(0.1, ...wrong.map((r) => r.proof.falsePerYear));
  const mine = chosen && proofOf(chosen, by), own = chosen ? triesOf(chosen, by) : [], timed = own.flatMap((t) => (t.hours === null ? [] : [t.hours])), record = chosen ? [...chosen.floods].reverse() : [], reach = Math.max(12, ...timed), wide = chosen && SAID.some((w) => (proofOf(chosen, w)?.hours ?? 0) > 24) ? 48 : 24;
  return (
    <section className="stage scores">
      <div className="scene">
        <div className="tabs" role="group" aria-label={tr("Aviso", "Warning")}>
          {SAID.map((w) => { const some = tried(places, w), hours = middle(some.flatMap((t) => (t.hours === null ? [] : [t.hours]))); return (
            <button key={w} type="button" className={w} aria-pressed={w === by} disabled={!has(w)} onClick={() => setBy(w)}><span><Sign grade={w} />{names[w]}</span><b>{some.length ? <>{some.filter((t) => t.good).length}<small>{tr("de", "of")} {some.length}</small></> : tr("não há", "none")}</b><em>{hours === null ? tr("neste rio", "on this river") : tr(`costuma vir ${short(hours)} antes`, `usually ${short(hours)} before`)}</em></button>
          ); })}
        </div>
        <Scroll><Leads rows={rows} order={order} chosen={chosen?.slug ?? null} onOrder={setOrder} onChoose={onChoose} onLit={onLit} /></Scroll>
      </div>
      <aside className="side">
        {chosen ? <Who place={chosen} towns={towns} onClose={() => onChoose(null)} line={mine ? `${tr(`${floods(mine.floods)} ${mine.floods === 1 ? "testada" : "testadas"} das ${chosen.floods.length} do registro.`, mine.floods > 1 && mine.floods === chosen.floods.length ? `All ${count(mine.floods)} floods on record were tested.` : `${count(mine.floods)} of the ${chosen.floods.length} floods on record ${mine.floods === 1 ? "was" : "were"} tested.`)} ${tr("Escolha uma para ver a água chegar.", "Choose one to watch the water arrive.")}` : tr("Os avisos daqui ainda não foram testados.", "The warnings here have not been tested yet.")} />
          : <header className="who"><h2>{tr("Quanto os avisos acertam", "How well the warnings do")}<small>{where ?? "Rio Grande do Sul"}</small></h2><p>{all.length ? `${floods(all.length)} ${tr(`de ${from} a ${to}. Cada ano foi previsto só com o que veio antes dele.`, `from ${from} to ${to}. Each year was forecast only from what came before it.`)}` : tr("Nenhuma enchente testada aqui.", "No flood was tested here.")}</p></header>}
        <Scroll>
          {chosen ? (
            <div className="cards proof-of">
              <Card title={tr("Cada enchente", "Each flood")} note={tr(`${ofThe(by)} veio`, "when the warning came")} className="tall">
                <div className="levels olds least" style={{ "--rows": record.length } as React.CSSProperties}>{record.map((f) => { const t = own.find((o) => o.flood === f), late = t && !t.good; return <button key={f.start} type="button" className={!t ? "out" : late ? "late" : ""} onClick={() => onFlood({ place: chosen, flood: f })}><span>{monthShort(f.top)}</span><time>{metres(f.peak)}</time><div className="thread">{t && t.hours !== null && <i style={{ width: `${Math.max(1, (t.hours / reach) * 100)}%` }} />}</div><em>{!t ? (towns.grades[chosen.slug] === "flood" && f === chosen.floods.at(-1) ? tr("agora", "now") : tr("sem teste", "not tested")) : t.hours === null ? tr("avisada", "warned") : t.hours < 1 ? tr("sem aviso", "no warning") : `${short(t.hours)} ${tr("antes", "before")}`}</em></button>; })}</div>
              </Card>
              <Card title={`${names[by]} ${tr("em", "in")} ${chosen.name}`}>
                {mine ? <><dl className="pair"><Fact label={tr("Avisadas com 3 horas ou mais", "Warned 3 hours or more before")} big>{mine.warned} {tr("de", "of")} {mine.floods}</Fact></dl><dl className="pair four"><Fact label={tr("Costuma vir", "Usually comes")}>{mine.hours === null ? tr("sem conta", "unknown") : `${short(mine.hours)} ${tr("antes", "before")}`}</Fact><Fact label={tr("A menor antecedência", "Shortest lead")}>{timed.length ? short(Math.min(...timed)) : tr("sem conta", "unknown")}</Fact><Fact label={tr("Avisos falsos", "False warnings")}>{decimal(mine.falsePerYear)} {tr("por ano", "a year")}</Fact><Fact label={tr("Inunda em", "Floods at")}>{metres(chosen.flood)}</Fact></dl></> : <p className="hint">{tr("Este aviso não existe aqui.", "There is no such warning here.")}</p>}
              </Card>
              <Card title={tr("Os avisos daqui", "The warnings here")} note={tr("antes da inundação", "before the flood")}>
                <div className="early">{SAID.map((w) => { const p = proofOf(chosen, w); return p && <div key={w} className={w}><span>{names[w]}, {p.warned} {tr("de", "of")} {p.floods}</span><em>{p.hours === null ? "" : `${short(p.hours)} ${tr("antes", "before")}`}</em><div className="thread"><i style={{ width: `${Math.min(100, ((p.hours ?? 0) / wide) * 100)}%` }} /></div></div>; })}</div>
              </Card>
              <Card title={tr("Com quanto tempo", "How long before")} note={tr("enchentes", "floods")}><Spans tries={own} /></Card>
              <Card title={tr("Quanto isso prova", "How much this proves")} className="last">
                <p className="hint">{(mine?.floods ?? 0) <= 2 ? tr("Pouco: com uma ou duas enchentes testadas, acertar todas ainda pode ser sorte.", "Little: with one or two floods tested, getting all of them right may still be luck.") : (mine?.floods ?? 0) < 8 ? tr("Alguma coisa: são poucas enchentes, e a próxima pode ser diferente.", "Something: these are few floods, and the next one may be different.") : tr("Bastante para uma régua só, mas a próxima enchente pode ser diferente de todas estas.", "Quite a lot for a single gauge, but the next flood may be unlike any of these.")}</p>
                {record.length > own.length && <p className="hint">{tr("Sem teste são as de antes de haver história para prever, ou em que a régua falhou.", "The ones not tested came before there was enough history to forecast from, or while the gauge was failing.")}</p>}
              </Card>
            </div>
          ) : (
            <div className="cards proof">
              <Card title={tr("Ano a ano", "Year by year")} note={tr(`com ${ofThe(by).slice(2)} a tempo`, "warned in time")}><Years tries={all} /><p className="hint">{tr("Cada ponto é uma enchente. Em vermelho, o aviso veio com menos de 3 horas.", "Each dot is a flood. In red, the warning came less than 3 hours before.")}</p></Card>
              <Card title={tr("Com quanto tempo", "How long before")} note={tr("enchentes", "floods")}><Spans tries={all} /></Card>
              <Card title={tr("Menos tempo para agir", "Least time to act")} note={tr(`${ofThe(by)} veio antes`, "how long before")} className="tall"><Least tries={all} places={places} onFlood={onFlood} onLit={onLit} /></Card>
              <Card title={tr("Onde mais avisa à toa", "Most false warnings")} note={tr("falsos por ano", "a year")}>
                <div className="levels ranks">{wrong.map((r) => <button key={r.place.slug} type="button" onClick={() => onChoose(r.place.slug)} onPointerEnter={() => onLit(r.place.slug)} onPointerLeave={() => onLit(null)}><span>{r.place.name}</span><div className="thread"><i style={{ width: `${(r.proof.falsePerYear / noisy) * 100}%` }} /></div><em>{decimal(r.proof.falsePerYear)}</em></button>)}</div>
              </Card>
              <Card title={tr("O que isso prova", "What this proves")}><p className="hint">{tr("São enchentes passadas. Ao vivo, a previsão só roda desde 26 de dezembro de 2026.", "These are past floods. The live forecast has been running only since 26 December 2026.")}</p><p className="hint">{tr("Onde houve uma ou duas enchentes, acertar todas ainda prova pouco.", "Where there were one or two floods, getting all of them right still proves little.")}</p><p className="hint">{tr("Nos rios lentos, o nível passou do “pode chegar a” em cerca de 2 de cada 10 vezes: ele não é o pior caso.", "On the slow rivers, the level went above “could reach” about 2 times in 10: that number is not the worst case.")}</p></Card>
            </div>
          )}
        </Scroll>
      </aside>
    </section>
  );
}
