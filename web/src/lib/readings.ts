/** Readings of the service of ANA, made into hours by the rules of pipeline/clean.py. */
export type Row = { at: string; cm: number | null; rain: number | null };
const HOUR = 3_600_000, BELOW = 1000, ABOVE = 3500, JUMP = 200; // cm: from the usual level of the gauge, and from the readings around it
const middle = (all: number[]) => { const s = [...all].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const field = (row: string, name: string) => row.match(new RegExp(`<${name}>\\s*([^<]*?)\\s*</`))?.[1] || null;

/** The hours of a gauge, from the oldest. A reading belongs to the hour it completes, and one that the readings around it deny is left out. */
export function hoursFrom(xml: string, usual: number): Row[] {
  const seen = new Map<number, { cm: number | null; rain: number | null }>();
  for (const [row] of xml.matchAll(/<DadosHidrometereologicos[\s\S]*?<\/DadosHidrometereologicos>/g)) {
    const when = field(row, "DataHora"), level = field(row, "Nivel"), rain = field(row, "Chuva"); if (!when) continue;
    // The clock of the gauges has no zone: it is kept as it is written.
    const cm = level === null ? null : Number(level), mm = rain === null ? null : Number(rain);
    seen.set(Date.parse(`${when.replace(" ", "T")}Z`), { cm: cm !== null && cm !== 0 && cm >= usual - BELOW && cm <= usual + ABOVE ? cm : null, rain: mm !== null && mm >= 0 && mm <= 60 ? mm : null });
  }
  const all = [...seen].sort(([a], [b]) => a - b), hours = new Map<number, Row>();
  all.forEach(([at, { cm, rain }], i) => {
    const hour = Math.ceil(at / HOUR) * HOUR, around = all.slice(Math.max(0, i - 2), i + 3).flatMap(([, r]) => (r.cm === null ? [] : [r.cm]));
    // Between two readings an hour apart the river has time to move much more than in fifteen minutes.
    const steps = all.slice(Math.max(1, i - 4), i + 1).map(([to], k) => to - all[Math.max(1, i - 4) + k - 1][0]), most = steps.length && middle(steps) >= 0.75 * HOUR ? JUMP : JUMP / 4;
    const row = hours.get(hour) ?? { at: new Date(hour).toISOString().slice(0, 19), cm: null, rain: null };
    // One that is sent alone has nobody around to deny it.
    if (cm !== null && (around.length < 3 || Math.abs(cm - middle(around)) <= most)) row.cm = cm;
    if (rain !== null) row.rain = (row.rain ?? 0) + rain;
    hours.set(hour, row);
  });
  return [...hours.values()].filter((r) => r.cm !== null || r.rain !== null);
}
