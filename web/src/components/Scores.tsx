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
            <tr>{WARN.flatMap((w) => [<th key={`${w}a`} scope="col">Avisadas</th>, <th key={`${w}b`} scope="col">Antes</th>, <th key={`${w}c`} scope="col">Falsos por ano</th>])}</tr>
          </thead>
          <tbody>
            {places.map((p) => (
              <tr key={p.slug} className={chosen === p.slug ? "on" : ""}>
                <th scope="row"><button type="button" onClick={() => onChoose(p.slug)}>{p.name}<small>{p.river}</small></button></th><td>{metres(p.flood)}</td>
                {WARN.flatMap((w) => { const s = p.scores[w]; return [<td key={`${w}a`}><b>{s ? `${s.warned} de ${s.floods}` : "—"}</b></td>, <td key={`${w}b`}>{s ? span(s.median) : "—"}</td>, <td key={`${w}c`}>{s ? decimal(s.falsePerYear) : "—"}</td>]; })}
              </tr>
            ))}
          </tbody>
        </table>
        <div className="notes">
          <p>Avisada quer dizer com 3 horas ou mais de antecedência. Em metade das enchentes o aviso veio pelo menos com o tempo da coluna Antes.</p>
          <p>As quatro enchentes perdidas são as de Estrela em 2022, quando a régua tinha pouca história para aprender.</p>
          <p>Estrela e Lajeado usam a mesma régua, por isso os números são iguais.</p>
          <p>Nova Palmira avisa falso mais vezes que as outras. Ali um aviso é um pedido para olhar o rio, não uma certeza.</p>
          <p>A previsão está no ar desde 26 de dezembro de 2026 e ainda não passou por uma enchente ao vivo.</p>
        </div>
      </Scroll>
    </section>
  );
}
