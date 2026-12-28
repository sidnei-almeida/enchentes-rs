import "server-only";
import { neon } from "@neondatabase/serverless";
import { hoursFrom } from "./readings";

/** The second way for the river to get here. The first is the workflow `live`; when it is late and somebody is looking, the site asks ANA by
 * itself for the gauges of the towns. Only levels and rain: the forecast waits for `live`, which later writes over all of this. */
const SERVICE = "http://telemetriaws1.ana.gov.br/ServiceANA.asmx/DadosHidrometeorologicos", DAY = 86_400_000, AT_ONCE = 2; // more than two at a time and ANA refuses them (429)
const day = (at: number) => new Date(at - 3 * 3_600_000).toISOString().slice(0, 10).split("-").reverse().join("/");

export async function refresh(): Promise<number> {
  const sql = neon(process.env.NEON_URL!);
  await sql`create table if not exists asked (id int primary key, at timestamptz)`;
  // Whoever comes first asks for everybody, once in ten minutes.
  const mine = await sql`insert into asked values (1, now()) on conflict (id) do update set at = now() where asked.at < now() - interval '10 minutes' returning id`;
  if (!mine.length) return 0;
  const gauges = (await sql`select g.code, g.usual, to_char(max(r.at), 'YYYY-MM-DD"T"HH24:MI:SS') as last from gauges g left join readings r on r.code = g.code and r.cm is not null where g.code in (select gauge from places) group by g.code, g.usual`) as { code: string; usual: number | null; last: string | null }[];
  const now = Date.now(), waiting = [...gauges], rows: { code: string; at: string; cm: number | null; rain: number | null }[] = [];
  await Promise.all(Array.from({ length: AT_ONCE }, async () => {
    for (let g = waiting.pop(); g; g = waiting.pop()) {
      const { code, usual, last } = g;
      try {
        const ask = () => fetch(`${SERVICE}?codEstacao=${code}&dataInicio=${day(now - DAY)}&dataFim=${day(now + DAY)}`, { cache: "no-store", signal: AbortSignal.timeout(12_000) });
        let reply = await ask();
        if (reply.status === 429) { await new Promise((go) => setTimeout(go, 1500)); reply = await ask(); }
        if (reply.ok) rows.push(...hoursFrom(await reply.text(), usual ?? 0).filter((r) => !last || r.at >= last).map((r) => ({ code, ...r })));
      } catch { /* One gauge that fails does not silence the others. */ }
    }
  }));
  if (rows.length) await sql`insert into readings (code, at, cm, rain) select * from unnest(${rows.map((r) => r.code)}::text[], ${rows.map((r) => r.at)}::timestamp[], ${rows.map((r) => r.cm)}::real[], ${rows.map((r) => r.rain)}::real[]) on conflict (code, at) do update set cm = coalesce(excluded.cm, readings.cm), rain = coalesce(excluded.rain, readings.rain)`;
  return rows.length;
}
