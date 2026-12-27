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

/** The river in every chart of the panel: still lines of water that fade with depth, and the line of its level, red where it is over the flood level. */
export function River({ dots, bottom, width, flood, unit, thick = 1.7 }: { dots: Dot[]; bottom: number; width: number; /** Where the flood level is, in pixels. */ flood: number; unit: number; thick?: number }) {
  const id = useId(), top = Math.min(...dots.map((d) => d.y), bottom), line = curve(dots), body = under(dots, bottom);
  return (
    <g className="river">
      <defs>
        <pattern id={`${id}l`} width={8} height={5 * unit} patternUnits="userSpaceOnUse"><rect width={8} height={1} /></pattern>
        <pattern id={`${id}r`} className="hot" width={8} height={5 * unit} patternUnits="userSpaceOnUse"><rect width={8} height={1} /></pattern>
        <linearGradient id={`${id}g`} x1={0} x2={0} y1={top} y2={bottom} gradientUnits="userSpaceOnUse"><stop offset={0} stopColor="#fff" stopOpacity={0.5} /><stop offset={1} stopColor="#fff" stopOpacity={0.04} /></linearGradient>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x={0} y={0} width={width} height={bottom}><path d={body} fill={`url(#${id}g)`} /></mask>
        <clipPath id={`${id}o`}><rect x={-9} y={-99} width={width + 18} height={Math.max(0, flood + 99)} /></clipPath><clipPath id={`${id}u`}><rect x={-9} y={flood} width={width + 18} height={Math.max(0, bottom - flood + 9)} /></clipPath>
      </defs>
      <g mask={`url(#${id}m)`}><rect y={Math.max(0, flood)} width={width} height={Math.max(0, bottom - Math.max(0, flood))} fill={`url(#${id}l)`} />{flood > 0 && <rect width={width} height={Math.min(bottom, flood)} fill={`url(#${id}r)`} />}</g>
      <path className="came" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}u)`} /><path className="came over" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}o)`} />
    </g>
  );
}
