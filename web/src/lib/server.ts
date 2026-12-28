import "server-only";
import { neon } from "@neondatabase/serverless";
import { reliefOf, speedFrom } from "./risk";
import type { Film, Forecast, Gauge, Hour, Pass, Place, State, Street, Warning } from "./types";

const HOUR = 3_600_000, DAYS = 6;
/** The database keeps the hours of Rio Grande do Sul, which has no summer time. */
const time = (text: string) => Date.parse(`${text}-03:00`);
type Row = Record<string, never>;

export async function load(): Promise<State> {
  const sql = neon(process.env.NEON_URL!);
  const [places, gauges, risk, streets, floods, scores, readings, forecasts, passes] = (await Promise.all([
    sql`select * from places order by place_order`,
    sql`select code, name, river, town, lon, lat, usual, marks, since from gauges`,
    sql`select * from risk order by slug, level`,
    sql`select * from streets order by slug, level, street`,
    sql`select slug, to_char(start, 'YYYY-MM-DD"T"HH24:MI:SS') as start, hours_to_peak, peak_cm, cm_per_hour, observation_h, attention_h, alarm_h from floods order by start`,
    sql`select * from scores`,
    sql`select code, to_char(at, 'YYYY-MM-DD"T"HH24:MI:SS') as at, cm, rain from readings left join (select code, max(at) as last from readings where cm is not null and at > (select max(at) from readings) - interval '15 days' group by code) as heard using (code)
      where at > (select max(at) from readings) - make_interval(hours => 14) or (code in (select gauge from places) and at > least((select max(at) from readings) - make_interval(days => ${DAYS}), last - interval '80 hours')) order by readings.at`,
    sql`select distinct on (code) code, to_char(hour, 'YYYY-MM-DD"T"HH24:MI:SS') as hour, to_char(made, 'YYYY-MM-DD"T"HH24:MI:SS') as made, warning, gauge, h6, h6_high, h12, h12_high, h24, h24_high, h48, h48_high from forecasts order by code, forecasts.hour desc`,
    sql`select distinct on (slug) slug, to_char(at, 'YYYY-MM-DD"T"HH24:MI:SS') as at, cm, km2, drawn, shared, apart, sees, wind, to_char(next, 'YYYY-MM-DD"T"HH24:MI:SS') as next from passes order by slug, passes.at desc`,
  ])) as unknown as Row[][];

  const hours = new Map<string, Hour[]>(), rain = new Map<string, number>(), now = Date.now();
  for (const r of readings) {
    // The row of an hour that has not ended yet is already there: it counts as now.
    const at = Math.min(time(r.at), now);
    if (r.cm !== null) hours.set(r.code, [...(hours.get(r.code) ?? []), [at, r.cm]]);
    if (r.rain !== null && at > now - 24 * HOUR) rain.set(r.code, (rain.get(r.code) ?? 0) + r.rain);
  }
  const said = (code: string): Forecast | null => {
    const f = forecasts.find((one) => one.code === code);
    const ahead = f ? ([[6, f.h6, f.h6_high], [12, f.h12, f.h12_high], [24, f.h24, f.h24_high], [48, f.h48, f.h48_high]] as [number, number | null, number | null][]).flatMap(([h, cm, high]) => (cm === null || high === null ? [] : [{ h, cm, high: Math.max(cm, high) }])) : [];
    return f && ahead.length ? { hour: time(f.hour), made: time(f.made), warning: f.warning as Warning, gauge: f.gauge, ahead } : null;
  };

  const passed = (slug: string): Pass | null => { const p = passes.find((r) => r.slug === slug); return p ? { at: time(p.at), cm: p.cm, km2: p.km2, drawn: p.drawn, shared: p.shared, apart: p.apart, sees: p.sees, wind: p.wind, next: p.next ? time(p.next) : null } : null; };

  return {
    read: now,
    places: places.map((p): Place => ({
      slug: p.slug, name: p.name, gauge: p.gauge, river: p.river, basin: p.valley, order: p.place_order, lon: p.lon, lat: p.lat,
      attention: p.attention, alert: p.alert, flood: p.flood, source: p.source, usual: gauges.find((g) => g.code === p.gauge)?.usual ?? 0,
      hours: hours.get(p.gauge) ?? [], rain24: rain.get(p.gauge) ?? null, forecast: said(p.gauge),
      feeds: p.feeds ?? [], pass: passed(p.slug),
      steps: !risk.some((r) => r.slug === p.slug) ? reliefOf(p.slug) : risk.filter((r) => r.slug === p.slug).map((r) => ({
        level: r.level, source: r.source, home: r.home, homeLow: r.home_low, homeHigh: r.home_high, schoolHigh: r.school_high, healthHigh: r.health_high,
        floods: r.floods ?? 0, hours: r.hours, fastest: r.hours_fastest,
      })),
      streets: streets.filter((r) => r.slug === p.slug).map((r): Street => ({ name: r.street, bridge: r.bridge, main: ["trunk", "primary", "secondary", "motorway"].includes(r.kind), level: r.level })),
      floods: floods.filter((r) => r.slug === p.slug).map((r) => ({ start: time(r.start), top: time(r.start) + (r.hours_to_peak ?? 24) * HOUR, timed: r.hours_to_peak !== null, peak: r.peak_cm, speed: r.cm_per_hour, observation: r.observation_h, attention: r.attention_h, alarm: r.alarm_h })),
      scores: Object.fromEntries(scores.filter((r) => r.slug === p.slug).map((r) => [r.warning, {
        years: r.years, floods: r.floods, warned: r.warned, median: r.median_hours, falseWarnings: r.false_warnings, falsePerYear: r.false_per_year,
      }])),
    })),
    gauges: gauges.map((g): Gauge => { const mine = hours.get(g.code) ?? []; return { code: g.code, name: g.name, river: g.river, town: g.town, lon: g.lon, lat: g.lat, last: mine.at(-1) ?? null, speed: speedFrom(mine), marks: g.marks, since: g.since }; }),
  };
}

/** The shape of the water in one pass of the radar (pipeline/passes.py). */
export async function loadPass(slug: string, at: number): Promise<string | null> {
  const sql = neon(process.env.NEON_URL!), hour = new Date(at - 3 * HOUR).toISOString().slice(0, 19);
  return ((await sql`select shape from passes where slug = ${slug} and at = ${hour}::timestamp`) as { shape: string }[])[0]?.shape ?? null;
}

/** Every flood of a gauge, hour by hour (pipeline/films.py). */
export async function loadFilms(gauge: string): Promise<Film[]> {
  const sql = neon(process.env.NEON_URL!);
  const rows = (await sql`select to_char(start, 'YYYY-MM-DD"T"HH24:MI:SS') as start, to_char(begins, 'YYYY-MM-DD"T"HH24:MI:SS') as begins, ended, came, middle, high from films where gauge = ${gauge} order by films.start`) as unknown as (Omit<Film, "start" | "begins"> & { start: string; begins: string })[];
  return rows.map((r) => ({ ...r, start: time(r.start), begins: time(r.begins) }));
}
