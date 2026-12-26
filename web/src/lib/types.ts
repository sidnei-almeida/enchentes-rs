export type Warning = "none" | "observation" | "attention" | "alarm";
/** One hour of a gauge: the time in milliseconds, and the level in cm. */
export type Hour = [at: number, cm: number];

export type Step = {
  level: number; source: "outline" | "satellite" | "terrain" | "countryside";
  home: number; homeLow: number; homeHigh: number; schoolHigh: number; healthHigh: number;
  /** Floods on record that got here, and the hours they took from the flood level: the usual and the fastest. */
  floods: number; hours: number | null; fastest: number | null;
};
export type Street = { name: string; bridge: boolean; main: boolean; level: number };
export type Flood = { start: number; /** When it was highest. Where nobody measured it, a day after the start, which is good enough for the month. */ top: number; peak: number; speed: number | null; observation: number | null; attention: number | null; alarm: number | null };
export type Score = { years: number; floods: number; warned: number; median: number; falseWarnings: number; falsePerYear: number };
export type Forecast = { hour: number; made: number; warning: Warning; gauge: string; h6: number; h6High: number; h12: number; h12High: number };
export type Feed = { code: string; name: string; river: string; lon: number; lat: number; last: Hour | null; speed: number | null };

export type Place = {
  slug: string; name: string; gauge: string; river: string; valley: "Taquari" | "Caí"; order: number; lon: number; lat: number;
  attention: number; alert: number; flood: number; /** Where the river stands on a common day. At Estrela a dam keeps it at 13 m. */ usual: number;
  hours: Hour[]; rain24: number | null; forecast: Forecast | null; feeds: Feed[];
  steps: Step[]; streets: Street[]; floods: Flood[]; scores: Partial<Record<Warning, Score>>;
};
/** An old flood, hour by hour: what came, and what the forecast had said 6 and 12 hours before. */
export type Past = { slug: string; flood: string; hours: { at: number; came: number | null; middle: number | null; high: number | null; middle6: number | null; high6: number | null }[] };
export type State = { read: number; places: Place[]; past: Past[] };
