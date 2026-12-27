import { useId } from "react";

export type Dot = { x: number; y: number; /** The gauge was silent before this one: the line starts again. */ gap?: boolean };
/** A soft line through every reading that never goes above or below what was read. */
export function curve(dots: Dot[]): string {
  const runs: Dot[][] = []; for (const d of dots) { if (d.gap || !runs.length) runs.push([]); runs.at(-1)!.push(d); }
  return runs.map((run) => {
    const n = run.length, k = run.slice(1).map((p, i) => (p.y - run[i].y) / Math.max(1e-6, p.x - run[i].x));
    const m = run.map((_, i) => (n < 2 ? 0 : i === 0 ? k[0] : i === n - 1 ? k[n - 2] : k[i - 1] * k[i] <= 0 ? 0 : (2 * k[i - 1] * k[i]) / (k[i - 1] + k[i])));
    return run.map((p, i) => { if (!i) return `M${p.x.toFixed(1)} ${p.y.toFixed(1)}`; const a = run[i - 1], h = (p.x - a.x) / 3; return `C${(a.x + h).toFixed(1)} ${(a.y + m[i - 1] * h).toFixed(1)} ${(p.x - h).toFixed(1)} ${(p.y - m[i] * h).toFixed(1)} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`; }).join("") + (n === 1 ? "h0.1" : "");
  }).join("");
}
/** The line closed down to the bottom of the chart; silences are bridged only in the shade under it. */
export const under = (dots: Dot[], bottom: number) => (dots.length ? `${curve(dots.map(({ x, y }) => ({ x, y })))}L${dots.at(-1)!.x.toFixed(1)} ${bottom}L${dots[0].x.toFixed(1)} ${bottom}Z` : "");

/** The river in a small frame: its line over a light that fades with depth, red over the flood level. */
export function Trace({ dots, bottom, width, flood, unit }: { dots: Dot[]; bottom: number; width: number; flood: number; unit: number }) {
  const id = useId(), top = Math.min(...dots.map((d) => d.y), bottom), body = under(dots, bottom), line = curve(dots), fade = (name: string, color: string, from: number) => <linearGradient id={`${id}${name}`} x1={0} x2={0} y1={top} y2={bottom} gradientUnits="userSpaceOnUse"><stop offset={0} stopColor={color} stopOpacity={from} /><stop offset={1} stopColor={color} stopOpacity={0} /></linearGradient>;
  return (
    <g className="river">
      <defs>{fade("w", "#cfe0e8", 0.2)}{fade("r", "#ff3244", 0.42)}<clipPath id={`${id}o`}><rect x={-9} y={-99} width={width + 18} height={Math.max(0, flood + 99)} /></clipPath><clipPath id={`${id}u`}><rect x={-9} y={flood} width={width + 18} height={Math.max(0, bottom - flood + 9)} /></clipPath></defs>
      <path d={body} fill={`url(#${id}w)`} clipPath={`url(#${id}u)`} />{flood > top && <path d={body} fill={`url(#${id}r)`} clipPath={`url(#${id}o)`} />}
      <path className="came" d={line} strokeWidth={1.6 * unit} clipPath={`url(#${id}u)`} /><path className="came over" d={line} strokeWidth={1.6 * unit} clipPath={`url(#${id}o)`} />
    </g>
  );
}

/** The river in every chart of the panel: its surface, and under it the same line again and again, fading with depth as in the emblem. Red is over the flood level. */
export function River({ dots, bottom, width, flood, unit, thick = 1.7 }: { dots: Dot[]; bottom: number; width: number; /** Where the flood level is, in pixels. */ flood: number; unit: number; thick?: number }) {
  const id = useId(), top = Math.min(...dots.map((d) => d.y), bottom), line = curve(dots), body = under(dots, bottom), step = 5.5 * unit, lines = Array.from({ length: Math.max(0, Math.min(40, Math.ceil((bottom - top) / step))) }, (_, n) => <use key={n} href={`#${id}s`} y={(n + 1) * step} />);
  return (
    <g className="river">
      <defs>
        <path id={`${id}s`} d={curve(dots.map(({ x, y }) => ({ x, y })))} />
        <linearGradient id={`${id}g`} x1={0} x2={0} y1={top} y2={bottom} gradientUnits="userSpaceOnUse"><stop offset={0} stopColor="#fff" stopOpacity={0.62} /><stop offset={1} stopColor="#fff" stopOpacity={0.04} /></linearGradient>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x={0} y={0} width={width} height={bottom}><path d={body} fill={`url(#${id}g)`} /></mask>
        <clipPath id={`${id}o`}><rect x={-9} y={-99} width={width + 18} height={Math.max(0, flood + 99)} /></clipPath><clipPath id={`${id}u`}><rect x={-9} y={flood} width={width + 18} height={Math.max(0, bottom - flood + 9)} /></clipPath>
      </defs>
      <g className="depth" mask={`url(#${id}m)`}><g clipPath={`url(#${id}u)`}>{lines}</g>{flood > top && <g className="hot" clipPath={`url(#${id}o)`}>{lines}</g>}</g>
      <path className="came" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}u)`} /><path className="came over" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}o)`} />
    </g>
  );
}

/** A drawing that is seen only up to a point. The window goes one way and what is behind it goes the other, so while something plays the browser slides
 * two finished pictures and draws nothing again. */
export const Reveal = ({ to, width, height, children }: { to: number; width: number; height: number; children: React.ReactNode }) => (
  <div className="reveal" style={{ transform: `translateX(${(to - width).toFixed(1)}px)` }}><svg width={width} height={height} aria-hidden style={{ transform: `translateX(${(width - to).toFixed(1)}px)` }}>{children}</svg></div>
);
/** Where the chart is now: a hairline, a bead on the line, and what it says. */
export const Cursor = ({ x, y, top, bottom, back, children }: { x: number; y: number | null; top: number; bottom: number; back?: boolean; children?: React.ReactNode }) => (
  <div className="cursor" style={{ transform: `translateX(${x.toFixed(1)}px)`, top, height: bottom - top }}><div className={`bead ${y === null ? "none" : ""}`} style={{ transform: `translateY(${((y ?? bottom) - top).toFixed(1)}px)` }}>{children && <span className={back ? "back" : ""}>{children}</span>}</div></div>
);
