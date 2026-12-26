import "server-only";
import { neon } from "@neondatabase/serverless";
import type { Feed, Forecast, Hour, Past, Place, State, Street, Warning } from "./types";

const HOUR = 3_600_000, DAYS = 6;
/** The database keeps the hours of Rio Grande do Sul, which has no summer time. */
const time = (text: string) => Date.parse(`${text}-03:00`);
type Row = Record<string, never>;

/** Average cm per hour over the last three hours. */
function speed(hours: Hour[]): number | null {
  const last = hours.at(-1), before = last && hours.findLast(([at]) => at <= last[0] - 3 * HOUR && at >= last[0] - 5 * HOUR);
  return last && before ? (last[1] - before[1]) / ((last[0] - before[0]) / HOUR) : null;
}

export async function load(): Promise<State> {
  const sql = neon(process.env.NEON_URL!);
  const [places, gauges, risk, streets, floods, scores, past, readings, forecasts] = (await Promise.all([
    sql`select * from places order by valley desc, place_order`,
    sql`select code, name, river, lon, lat, usual from gauges`,
    sql`select * from risk order by slug, level`,
    sql`select * from streets order by slug, level, street`,
    sql`select slug, to_char(start, 'YYYY-MM-DD"T"HH24:MI:SS') as start, hours_to_peak, peak_cm, cm_per_hour, observation_h, attention_h, alarm_h from floods order by start`,
    sql`select * from scores`,
    sql`select slug, flood, to_char(at, 'YYYY-MM-DD"T"HH24:MI:SS') as at, came, middle_6h, high_6h, middle_12h, high_12h from past order by past.at`,
    sql`select code, to_char(at, 'YYYY-MM-DD"T"HH24:MI:SS') as at, cm, rain from readings where at > (select max(at) from readings) - make_interval(days => ${DAYS}) order by readings.at`,
    sql`select distinct on (code) code, to_char(hour, 'YYYY-MM-DD"T"HH24:MI:SS') as hour, to_char(made, 'YYYY-MM-DD"T"HH24:MI:SS') as made, warning, gauge, h6, h6_high, h12, h12_high from forecasts order by code, forecasts.hour desc`,
  ])) as unknown as Row[][];

  const hours = new Map<string, Hour[]>(), rain = new Map<string, number>(), now = Date.now();
  for (const r of readings) {
    // The row of an hour that has not ended yet is already there: it counts as now.
    const at = Math.min(time(r.at), now);
    if (r.cm !== null) hours.set(r.code, [...(hours.get(r.code) ?? []), [at, r.cm]]);
    if (r.rain !== null && at > now - 24 * HOUR) rain.set(r.code, (rain.get(r.code) ?? 0) + r.rain);
  }
  const feed = (code: string): Feed | null => {
    const g = gauges.find((one) => one.code === code), mine = hours.get(code) ?? [];
    return g ? { code, name: g.name, river: g.river, lon: g.lon, lat: g.lat, last: mine.at(-1) ?? null, speed: speed(mine) } : null;
  };
  const said = (code: string): Forecast | null => {
    const f = forecasts.find((one) => one.code === code);
    return f ? { hour: time(f.hour), made: time(f.made), warning: f.warning as Warning, gauge: f.gauge, h6: f.h6, h6High: f.h6_high, h12: f.h12, h12High: f.h12_high } : null;
  };

  return {
    read: now,
    places: places.map((p): Place => ({
      slug: p.slug, name: p.name, gauge: p.gauge, river: p.river, valley: p.valley, order: p.place_order, lon: p.lon, lat: p.lat,
      attention: p.attention, alert: p.alert, flood: p.flood, usual: gauges.find((g) => g.code === p.gauge)?.usual ?? 0,
      hours: hours.get(p.gauge) ?? [], rain24: rain.get(p.gauge) ?? null, forecast: said(p.gauge),
      feeds: (FEEDS[p.gauge] ?? []).map(feed).filter((f) => f !== null),
      steps: risk.filter((r) => r.slug === p.slug).map((r) => ({
        level: r.level, source: r.source, home: r.home, homeLow: r.home_low, homeHigh: r.home_high, schoolHigh: r.school_high, healthHigh: r.health_high,
        floods: r.floods ?? 0, hours: r.hours, fastest: r.hours_fastest,
      })),
      streets: streets.filter((r) => r.slug === p.slug).map((r): Street => ({ name: r.street, bridge: r.bridge, main: ["trunk", "primary", "secondary", "motorway"].includes(r.kind), level: r.level })),
      floods: floods.filter((r) => r.slug === p.slug).map((r) => ({ start: time(r.start), top: time(r.start) + (r.hours_to_peak ?? 24) * HOUR, peak: r.peak_cm, speed: r.cm_per_hour, observation: r.observation_h, attention: r.attention_h, alarm: r.alarm_h })),
      scores: Object.fromEntries(scores.filter((r) => r.slug === p.slug).map((r) => [r.warning, {
        years: r.years, floods: r.floods, warned: r.warned, median: r.median_hours, falseWarnings: r.false_warnings, falsePerYear: r.false_per_year,
      }])),
    })),
    // A film ends with the last thing known: the river or what was said of it.
    past: Object.values(past.reduce((all: Record<string, Past>, r) => {
      const one = (all[`${r.slug} ${r.flood}`] ??= { slug: r.slug, flood: r.flood, hours: [] });
      one.hours.push({ at: time(r.at), came: r.came, middle: r.middle_12h, high: r.high_12h, middle6: r.middle_6h, high6: r.high_6h });
      return all;
    }, {})).map((one) => ({ ...one, hours: one.hours.slice(0, one.hours.findLastIndex((h) => h.came !== null || h.high !== null) + 1) })),
  };
}

/** The gauges whose water passes by each one, nearest first. */
const FEEDS: Record<string, string[]> = {
  "86510000": ["86472600", "86472000", "86500000", "86160000"], "86720000": ["86510000", "86560000", "86472600"], "86879300": ["86720000", "86780000", "86510000"],
  "87160000": ["87150000"], "87170000": ["87165001", "87163000", "87160000", "87168000"], "87270000": ["87170000", "87230000", "87165001"],
};
