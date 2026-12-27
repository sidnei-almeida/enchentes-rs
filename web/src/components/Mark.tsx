"use client";

import { count, metres, speedOf } from "@/lib/format";
import { isFresh, levelOf, mostOf, NAMES, silence, speedOfPlace, stepAt, thingsOf, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Small } from "./Flow";

export const Badge = ({ grade }: { grade: Grade }) => <span className={`badge ${grade}`}>{NAMES[grade]}</span>;

/** Where a place is: a thin upright line, in the colour of its warning. */
export const Sign = ({ grade }: { grade: Grade }) => <i className={`sign ${grade}`} aria-hidden />;

/** What a place has to say when the pointer is on it. */
export function Told({ place, grade, now }: { place: Place; grade: Grade; now: number }) {
  const last = place.hours.at(-1)?.[1] ?? null, most = mostOf(place), room = last === null ? null : place.flood - last, speed = speedOfPlace(place);
  return (
    <>
      <header><div><b>{place.name}</b><span>{place.river}</span></div><Badge grade={grade} /></header>
      <p className="big">{levelOf(place, now)}{isFresh(place, now) && speed !== null && <small>{speedOf(speed)}</small>}</p>
      {place.hours.length > 0 && <Small hours={place.hours} forecast={place.forecast} flood={place.flood} usual={place.usual} now={now} />}
      {grade === "blind" ? <p>{silence(place, now)}</p> : (
        <dl>
          <div><dt>{room !== null && room <= 0 ? "Passou" : "Falta"}</dt><dd>{room === null ? "—" : metres(Math.abs(room))}</dd></div>
          <div><dt>Inunda em</dt><dd>{metres(place.flood)}</dd></div>
          <div><dt>Pode chegar a</dt><dd>{most === null ? "—" : metres(most)}</dd></div>
          <div><dt>Chuva em 24 h</dt><dd>{place.rain24 === null ? "—" : `${Math.round(place.rain24)} mm`}</dd></div>
          {grade === "flood" && last !== null && <div className="hit"><dt>Alcançadas agora</dt><dd>até {count(stepAt(place, last)?.homeHigh ?? 0)} {thingsOf(place)}</dd></div>}
        </dl>
      )}
    </>
  );
}
