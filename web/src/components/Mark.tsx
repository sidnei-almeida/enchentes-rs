"use client";

import { useId } from "react";
import { count, metres, speedOf } from "@/lib/format";
import { isFresh, levelOf, mostOf, NAMES, share, silence, speedOfPlace, stepAt, thingsOf, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Small } from "./Flow";

export const Badge = ({ grade }: { grade: Grade }) => <span className={`badge ${grade}`}><i />{NAMES[grade]}</span>;

/** A drop that fills as the river comes near its flood level: empty on a common day, full when it floods. */
export function Drop({ grade, part }: { grade: Grade; part: number | null }) {
  const id = useId(), top = part === null ? 40 : part >= 1 ? -4 : 28.5 - Math.max(0.08, part) * 22;
  return (
    <svg className={`drop ${grade}`} viewBox="0 0 26 32" aria-hidden>
      <clipPath id={id}><path d="M13 2.5C13 2.5 3.5 13 3.5 19.5a9.5 9.5 0 0 0 19 0C22.5 13 13 2.5 13 2.5Z" /></clipPath>
      <path className="glass" d="M13 2.5C13 2.5 3.5 13 3.5 19.5a9.5 9.5 0 0 0 19 0C22.5 13 13 2.5 13 2.5Z" />
      <g clipPath={`url(#${id})`}><path className="fill" d={`M-26 ${top}q6.5 -2.6 13 0t13 0 13 0 13 0 13 0V40H-26Z`} /></g>
      <path className="rim" d="M13 2.5C13 2.5 3.5 13 3.5 19.5a9.5 9.5 0 0 0 19 0C22.5 13 13 2.5 13 2.5Z" />
      {grade === "blind" && <path className="rim" d="M10 16.5l6 6M16 16.5l-6 6" />}
    </svg>
  );
}
export const partOf = (p: Place, now: number) => (isFresh(p, now) ? share(p, p.hours.at(-1)![1]) : null);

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
