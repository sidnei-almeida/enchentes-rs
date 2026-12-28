export type Warning = "none" | "observation" | "attention" | "alarm";
/** One hour of a gauge: the time in milliseconds, and the level in cm. */
export type Hour = [at: number, cm: number];

export type Step = {
  level: number; source: "outline" | "satellite" | "terrain" | "countryside" | /** From the terrain alone, where there is no study. */ "relief";
  home: number; homeLow: number; homeHigh: number; schoolHigh: number; healthHigh: number;
  /** Floods on record that got here, and the hours they took from the flood level: the usual and the fastest. */
  floods: number; hours: number | null; fastest: number | null;
};
export type Street = { name: string; bridge: boolean; main: boolean; level: number };
export type Flood = { start: number; /** When it was highest. Where nobody measured it, a day after the start, which is good enough for the month. */ top: number; /** The hour of the top was measured. */ timed: boolean; peak: number; speed: number | null; observation: number | null; attention: number | null; alarm: number | null };
export type Score = { years: number; floods: number; warned: number; median: number; falseWarnings: number; falsePerYear: number };
/** What was said for some hours after `hour`: likely, and at most. Twelve hours in the two steep valleys, two days in the slower rivers. */
export type Forecast = { hour: number; made: number; warning: Warning; gauge: string; ahead: { h: number; cm: number; high: number }[] };
export type Gauge = {
  code: string; name: string; river: string; town: string; lon: number; lat: number; last: Hour | null; speed: number | null;
  /** Levels that half, 90% and 99% of its readings stay under, and the highest, since a year. */
  marks: [number, number, number, number] | null; since: number;
  /** It is silent, and shown by its last reading all the same. */ old?: boolean;
};

export type Place = {
  slug: string; name: string; gauge: string; river: string; basin: string; order: number; lon: number; lat: number;
  attention: number | null; alert: number | null; flood: number; /** Who gives those levels. */ source: "SGB" | "PRESS"; /** Where the river stands on a common day. At Estrela a dam keeps it at 13 m. */ usual: number;
  hours: Hour[]; rain24: number | null; forecast: Forecast | null; /** When the last forecast was made, if it is too old to be shown. */ late?: number; /** The gauge or the forecast is late, and the place is shown by the last thing known all the same. */ old?: boolean; /** Gauges above whose water passes by here. */ feeds: string[];
  /** What each level reaches: from a study, or counted on the water drawn from the terrain. */ steps: Step[]; streets: Street[]; floods: Flood[]; scores: Partial<Record<Warning, Score>>;
  /** The last time that the radar of the satellites passed over it. */ pass: Pass | null;
};
/** Water of a flood that the radar saw, in square kilometres, and what the map draws on the same ground at the level of that hour. `sees` is the share of that ground that it can judge. */
export type Pass = { at: number; cm: number | null; km2: number | null; drawn: number | null; shared: number | null; /** Water on ground that the river does not get to at that level: from the rain, or let in for the rice. */ apart: number | null; sees: number; /** Waves hid the water. */ wind: boolean; next: number | null };
/** A flood hour by hour from `begins`: what came and, where somebody was already forecasting, what had been said twelve hours before. */
export type Film = { start: number; begins: number; /** The river has been back for three days. */ ended: boolean; came: (number | null)[]; middle: (number | null)[] | null; high: (number | null)[] | null };
export type State = { read: number; places: Place[]; gauges: Gauge[] };
