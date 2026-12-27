"use client";

import { useEffect, useRef, useState } from "react";
import DRAWN from "@/lib/emblem.json";

const MARK = "M8.1 1.5H2.5V22.5H8.1M15.9 1.5H21.5V22.5H15.9";
/** The mark and the name, in one line. */
export const Name = () => (
  <svg className="name" viewBox={`0 0 ${34 + DRAWN.wide * 1.9} 24`} role="img" aria-label="Flood Watch RS">
    <path className="brackets" d={MARK} /><circle cx={12} cy={12} r={5} /><path className="letters" fillRule="evenodd" transform="translate(32 5.35) scale(1.9)" d={DRAWN.name} />
  </svg>
);

/** The state fills up with water while the map is on its way. It is drawn on the very spot of the map, border on border and square on square:
 * when the map is there the water runs out, the ground clears, and what is left is the map. */
export function Opening({ done }: { done: boolean }) {
  const born = useRef(0), [gone, setGone] = useState(false);
  useEffect(() => {
    born.current ||= performance.now();
    // It is never cut in the middle of filling up.
    const later = setTimeout(() => setGone(done), done ? Math.max(0, 1250 - (performance.now() - born.current)) : 0);
    return () => clearTimeout(later);
  }, [done]);
  return (
    <div className={`opening ${gone ? "gone" : ""}`} aria-hidden>
      <svg viewBox={`0 0 400 ${DRAWN.tall}`}>
        <path className="grid-of" d={DRAWN.grid} />
        {DRAWN.waves.map(({ d, c, o }, n) => <path key={d} className="wave" d={d} stroke={c} strokeOpacity={o} style={{ "--n": DRAWN.waves.length - n, "--m": n } as React.CSSProperties} />)}
        <path className="border-of" d={DRAWN.state + DRAWN.lakes} />
      </svg>
    </div>
  );
}
