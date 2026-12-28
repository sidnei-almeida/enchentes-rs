"use client";

import { count, metres, speedOf } from "@/lib/format";
import { levelOf, mostOf, NAMES, silence, sinceOf, speaks, speedOfPlace, stepAt, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Small } from "./Flow";

export const Badge = ({ grade }: { grade: Grade }) => <span className={`badge ${grade}`}><Sign grade={grade} />{NAMES[grade]}</span>;

/** A place on the map: a point, and the more it has to be watched the more of a target it is: a ring as thin as a hair, then the four ticks.
 * The shape says it without the colour, and the white of the ring keeps it apart from the red of its municipality. */
export const Sign = ({ grade }: { grade: Grade }) => (
  <svg className={`sign ${grade}`} viewBox="0 0 24 24" aria-hidden>
    {grade === "blind" ? <circle className="line" cx={12} cy={12} r={3.2} /> : <circle className="full" cx={12} cy={12} r={{ flood: 2.7, alarm: 2.7, attention: 2.7, observation: 2.7, none: 2.2 }[grade]} />}
    {(grade === "flood" || grade === "alarm") && <circle className="line" cx={12} cy={12} r={7} />}
    {grade === "flood" && <path className="line" d="M12 1V5M12 19V23M1 12H5M19 12H23" />}
    {grade === "attention" && <path className="line" d="M12 4V7.5M12 16.5V20M4 12H7.5M16.5 12H20" />}
  </svg>
);

/** What a place has to say when the pointer is on it. */
export function Told({ place, grade, now }: { place: Place; grade: Grade; now: number }) {
  const last = place.hours.at(-1)?.[1] ?? null, most = mostOf(place), room = last === null ? null : place.flood - last, speed = speedOfPlace(place);
  return (
    <>
      <header><div><b>{place.name}</b><span>{place.river}</span></div><Badge grade={grade} /></header>
      <p className="big">{levelOf(place, now)}{speaks(place, now) && speed !== null && <small>{speedOf(speed)}</small>}</p>
      {place.hours.length > 0 && <Small hours={place.hours} forecast={place.forecast} flood={place.flood} usual={place.usual} now={now} />}
      {grade === "blind" ? <p>{silence(place, now)}</p> : <>{place.old && <p>{sinceOf(place, now)}</p>}
        <dl>
          <div><dt>{room !== null && room <= 0 ? "Passou" : "Falta"}</dt><dd>{room === null ? "—" : metres(Math.abs(room))}</dd></div>
          <div><dt>Inunda em</dt><dd>{metres(place.flood)}</dd></div>
          <div><dt>Pode chegar a</dt><dd>{most === null ? "—" : metres(most)}</dd></div>
          <div><dt>Chuva em 24 h</dt><dd>{place.rain24 === null ? "—" : `${Math.round(place.rain24)} mm`}</dd></div>
          {grade === "flood" && last !== null && <div className="hit"><dt>{speaks(place, now) ? "Alcançadas agora" : "Alcançadas na leitura"}</dt><dd>até {count(stepAt(place, last)?.homeHigh ?? 0)} casas</dd></div>}
        </dl>
      </>}
    </>
  );
}
