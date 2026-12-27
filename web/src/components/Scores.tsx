import { decimal, metres, span } from "@/lib/format";
import { NAMES } from "@/lib/risk";
import type { Place, Warning } from "@/lib/types";
import { Scroll } from "./ui";

const WARN: Exclude<Warning, "none">[] = ["alarm", "attention", "observation"];
/** How the warnings did, place by place: one mark per flood on record, filled when it was warned three hours or more before. */
export function Scores({ places, chosen, onChoose }: { places: Place[]; chosen: string | null; onChoose: (slug: string) => void }) {
  return (
    <section className="panel scores">
      <header><div><h2>Quanto os avisos acertam</h2><p>Enchentes de 2021 a 2026, cada ano previsto só com o que veio antes dele</p></div></header>
      <Scroll>
        <table>
          <thead>
            <tr><th scope="col" rowSpan={2}>Lugar</th><th scope="col" rowSpan={2}>Inunda em</th>{WARN.map((w) => <th key={w} scope="colgroup" colSpan={3} className={w}><i className={w} />{NAMES[w]}</th>)}</tr>
            <tr>{WARN.flatMap((w) => [<th key={`${w}a`} scope="col">Avisadas</th>, <th key={`${w}b`} scope="col">Antecedência</th>, <th key={`${w}c`} scope="col">Falsos por ano</th>])}</tr>
          </thead>
          <tbody>
            {places.map((p) => (
              <tr key={p.slug} className={chosen === p.slug ? "on" : ""}>
                <th scope="row"><button type="button" onClick={() => onChoose(p.slug)}>{p.name}<small>{p.river}</small></button></th><td>{metres(p.flood)}</td>
                {WARN.flatMap((w) => { const s = p.scores[w]; return [<td key={`${w}a`} className="hits">{s ? <><b>{s.warned} de {s.floods}</b><i><u style={{ "--from": "0%", "--to": `${(s.warned / Math.max(1, s.floods)) * 100}%` } as React.CSSProperties} /></i></> : "—"}</td>, <td key={`${w}b`}>{s ? span(s.median) : "—"}</td>, <td key={`${w}c`}>{s ? decimal(s.falsePerYear) : "—"}</td>]; })}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="notes">
          <p>Avisada quer dizer com 3 horas ou mais de antecedência. Em metade das enchentes o aviso veio pelo menos com o tempo da coluna Antecedência.</p>
          <p>Nos vales do Taquari e do Caí a previsão olha 12 horas à frente e tem os três avisos. Nos outros rios, mais lentos, olha 48 horas e tem alarme e atenção.</p>
          <p>As quatro enchentes perdidas nos dois vales são as de Estrela em 2022, quando a régua tinha pouca história para aprender. Estrela e Lajeado usam a mesma régua, por isso os números são iguais.</p>
          <p>Iraí, Dona Francisca e Porto Alegre têm alarme curto ou falho. Nesses lugares a atenção é o aviso que conta, e ela vem falsa mais vezes. Nova Palmira também avisa falso mais que as outras.</p>
          <p>Lugares com uma ou duas enchentes ainda provam pouco, mesmo com todas avisadas.</p>
          <p>Com o rio alto, nos rios de 48 horas, o nível ficou abaixo do “pode chegar a” em cerca de 8 de cada 10 vezes. Ele não é o pior caso possível.</p>
          <p>A previsão está no ar desde 26 de dezembro de 2026. Estes números vêm de enchentes passadas, não do que ela acertou ao vivo.</p>
        </div>
      </Scroll>
    </section>
  );
}
