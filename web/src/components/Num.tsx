"use client";

import { useState } from "react";

/** Digits as lights, seven tall. Each string is a row. */
const LIGHTS: Record<string, string[]> = {
  "0": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"], "1": ["010", "110", "010", "010", "010", "010", "111"], "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
  "3": ["01110", "10001", "00001", "00110", "00001", "10001", "01110"], "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"], "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
  "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"], "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"], "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
  "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"], ",": ["0", "0", "0", "0", "0", "1", "1"], ".": ["0", "0", "0", "0", "0", "0", "1"],
};
type Dot = [x: number, y: number];
/** A dot is a line of no length with round ends. */
const drawn = (dots: Dot[]) => dots.map(([x, y]) => `M${x + 0.5} ${y + 0.5}h0`).join("");
const FIGURE = /^(\D*?)(\d[\d.,]*)(.*)$/, GROUPS = 4;
/** With `even` the digits are all as wide, so that a number that runs does not shake. */
function dotsOf(text: string, even: boolean): { wide: number; dots: Dot[] } {
  let left = 0; const dots: Dot[] = [];
  for (const c of text) { const rows = LIGHTS[c]; if (!rows) continue; const pad = even && c === "1" ? 1 : 0; rows.forEach((row, y) => [...row].forEach((bit, x) => { if (bit === "1") dots.push([left + pad + x, y]); })); left += rows[0].length + pad * 2 + 1; }
  return { wide: Math.max(1, left - 1), dots };
}

/** A figure in round lights, as tall as a capital letter; the words around it are small. When it changes, only the lights that differ go on and off. */
export function Num({ children, runs = false }: { children: string; /** It changes many times a second: nothing to animate. */ runs?: boolean }) {
  const [said, setSaid] = useState({ now: children, before: "" });
  if (said.now !== children) setSaid({ now: children, before: said.now });
  const [, first, figure, unit] = children.match(FIGURE) ?? [];
  if (!figure) return <span className="word">{children}</span>;
  const { wide, dots } = dotsOf(figure, runs), old = runs ? [] : dotsOf(said.before.match(FIGURE)?.[2] ?? "", false).dots, had = new Set(old.map(String)), has = new Set(dots.map(String)), fresh = dots.filter((d) => !had.has(String(d)));
  return (
    <span className="num">{first && <small className="first">{first.trim()} </small>}
      <svg viewBox={`0 0 ${wide} 7`} style={{ width: `${(wide * 0.72) / 7}em` }} aria-hidden>
        {runs ? <path d={drawn(dots)} /> : <><path d={drawn(dots.filter((d) => had.has(String(d))))} /><g key={`${said.before}>${children}`}><path className="gone" d={drawn(old.filter((d) => !has.has(String(d))))} />{Array.from({ length: GROUPS }, (_, n) => <path key={n} className="come" style={{ "--n": n } as React.CSSProperties} d={drawn(fresh.filter(([x, y]) => (x * 7 + y * 5) % GROUPS === n))} />)}</g></>}
      </svg><span>{figure}{unit && " "}</span>{unit && <small>{unit.trim()}</small>}
    </span>
  );
}
