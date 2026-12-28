"use client";

import { levelOf, mostOf, namesOf, silence, sinceOf, speaks, speedOfPlace, stepAt, type Grade } from "@/lib/risk";
import type { Place } from "@/lib/types";
import { Small } from "./Flow";
import { useSay } from "./Say";

export const Badge = ({ grade }: { grade: Grade }) => { const names = namesOf(useSay()); return <span className={`badge ${grade}`}><Sign grade={grade} />{names[grade]}</span>; };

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
  const s = useSay(), { t, metres, count, speedOf } = s, last = place.hours.at(-1)?.[1] ?? null, most = mostOf(place), room = last === null ? null : place.flood - last, speed = speedOfPlace(place);
  return (
    <>
      <header><div><b>{place.name}</b><span>{s.riverOf(place.river)}</span></div><Badge grade={grade} /></header>
      <p className="big">{levelOf(s, place, now)}{speaks(place, now) && speed !== null && <small>{speedOf(speed)}</small>}</p>
      {place.hours.length > 0 && <Small hours={place.hours} forecast={place.forecast} flood={place.flood} usual={place.usual} now={now} />}
      {grade === "blind" ? <p>{silence(s, place, now)}</p> : <>{place.old && <p>{sinceOf(s, place, now)}</p>}
        <dl>
          <div><dt>{room !== null && room <= 0 ? t("Passou", "Above by") : t("Falta", "Below by")}</dt><dd>{room === null ? "—" : metres(Math.abs(room))}</dd></div>
          <div><dt>{t("Inunda em", "Floods at")}</dt><dd>{metres(place.flood)}</dd></div>
          <div><dt>{t("Pode chegar a", "Could reach")}</dt><dd>{most === null ? "—" : metres(most)}</dd></div>
          <div><dt>{t("Chuva em 24 h", "Rain in 24 h")}</dt><dd>{place.rain24 === null ? "—" : `${Math.round(place.rain24)} mm`}</dd></div>
          {grade === "flood" && last !== null && <div className="hit"><dt>{speaks(place, now) ? t("Alcançadas agora", "Reached now") : t("Alcançadas na leitura", "Reached by then")}</dt><dd>{s.upTo(count(stepAt(place, last)?.homeHigh ?? 0))} {t("casas", "homes")}</dd></div>}
        </dl>
      </>}
    </>
  );
}
