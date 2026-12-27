import { decimal, metres } from "@/lib/format";
import { NAMES } from "@/lib/risk";
import type { Place, Warning } from "@/lib/types";
import { Card, Scroll } from "./ui";

const WARN: Exclude<Warning, "none">[] = ["alarm", "attention", "observation"];
/** How the warnings did, place by place, one line each: how many floods were warned three hours or more before. */
export function Scores({ places, where, chosen, onChoose, onLit }: { places: Place[]; /** The river of the filter. */ where: string | null; chosen: string | null; onChoose: (slug: string) => void; onLit: (slug: string | null) => void }) {
  const sum = (w: Exclude<Warning, "none">) => { const seen = new Set<string>(), some = places.filter((p) => p.scores[w] && !seen.has(p.gauge) && seen.add(p.gauge)).map((p) => p.scores[w]!); return { warned: some.reduce((n, s) => n + s.warned, 0), floods: some.reduce((n, s) => n + s.floods, 0) }; };
  return (
    <section className="scores">
      <div className="table">
        <header><h1>Quanto os avisos acertam</h1><p>{where ? `${where}. ` : ""}Enchentes de 2021 a 2026, cada ano previsto só com o que veio antes dele</p></header>
        <Scroll>
          <table>
            <thead>
              <tr><th scope="col" rowSpan={2}>Lugar</th><th scope="col" rowSpan={2}>Inunda em</th>{WARN.map((w) => <th key={w} scope="colgroup" colSpan={3} className={w}><i className={w} />{NAMES[w]}</th>)}</tr>
              <tr>{WARN.flatMap((w) => [<th key={`${w}a`} scope="col">Avisadas</th>, <th key={`${w}b`} scope="col">Antes</th>, <th key={`${w}c`} scope="col">Falsos/ano</th>])}</tr>
            </thead>
            <tbody>
              {places.map((p) => (
                <tr key={p.slug} className={chosen === p.slug ? "on" : ""} onPointerEnter={() => onLit(p.slug)} onPointerLeave={() => onLit(null)}>
                  <th scope="row"><button type="button" onClick={() => onChoose(p.slug)}>{p.name}<small>{p.river}</small></button></th><td>{metres(p.flood)}</td>
                  {WARN.flatMap((w) => { const s = p.scores[w]; return [<td key={`${w}a`} className="hits">{s ? <><i><u style={{ width: `${(s.warned / Math.max(1, s.floods)) * 100}%` }} /></i><b>{s.warned} de {s.floods}</b></> : "—"}</td>, <td key={`${w}b`}>{s ? `${Math.round(s.median)} h` : "—"}</td>, <td key={`${w}c`}>{s ? decimal(s.falsePerYear) : "—"}</td>]; })}
                </tr>
              ))}
            </tbody>
          </table>
        </Scroll>
      </div>
      <Scroll>
        <div className="cards one">
          <Card title="Enchentes avisadas" note="com 3 horas ou mais"><p className="three">{WARN.map((w) => { const { warned, floods } = sum(w); return <span key={w}><b>{floods ? `${warned}/${floods}` : "—"}</b>{NAMES[w].toLowerCase()}</span>; })}</p></Card>
          <Card title="Como ler"><p className="hint">Antes é a antecedência: em metade das enchentes o aviso veio pelo menos com esse tempo. Nos vales do Taquari e do Caí a previsão olha 12 horas à frente e tem os três avisos. Nos outros rios, mais lentos, olha 48 horas e tem alarme e atenção.</p></Card>
          <Card title="Onde ele falha"><p className="hint">Iraí, Dona Francisca e Porto Alegre têm alarme curto ou falho. Nesses lugares a atenção é o aviso que conta, e ela vem falsa mais vezes. Nova Palmira também avisa falso mais que as outras.</p><p className="hint">As quatro enchentes perdidas nos dois vales são as de Estrela em 2022, quando a régua tinha pouca história. Estrela e Lajeado usam a mesma régua, por isso os números são iguais.</p></Card>
          <Card title="Quanto isso prova"><p className="hint">Lugares com uma ou duas enchentes ainda provam pouco, mesmo com todas avisadas. Com o rio alto, nos rios de 48 horas, o nível ficou abaixo do “pode chegar a” em cerca de 8 de cada 10 vezes: ele não é o pior caso possível.</p><p className="hint">A previsão está no ar desde 26 de dezembro de 2026. Estes números vêm de enchentes passadas, não do que ela acertou ao vivo.</p></Card>
        </div>
      </Scroll>
    </section>
  );
}
