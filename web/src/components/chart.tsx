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

/** The lights that fill the charts, once for the whole page. */
export const Lights = () => <svg className="lights-of-charts" aria-hidden><defs>{["water", "hot", "grey"].map((c) => <pattern key={c} id={`lights-${c}`} className={c} width={5} height={5} patternUnits="userSpaceOnUse"><rect x={1} y={1} width={2} height={2} /></pattern>)}</defs></svg>;

/** The river in every chart of the panel: lights that fade with depth, and the line of its level, red where it is over the flood level. */
export function River({ dots, bottom, width, flood, unit, thick = 1.6 }: { dots: Dot[]; bottom: number; width: number; /** Where the flood level is, in pixels. */ flood: number; unit: number; thick?: number }) {
  const id = useId(), top = Math.min(...dots.map((d) => d.y), bottom), line = curve(dots), body = under(dots, bottom), over = Math.min(bottom, Math.max(0, flood));
  return (
    <g className="river">
      <defs>
        <linearGradient id={`${id}g`} x1={0} x2={0} y1={top} y2={bottom} gradientUnits="userSpaceOnUse"><stop offset={0} stopColor="#fff" stopOpacity={0.95} /><stop offset={1} stopColor="#fff" stopOpacity={0.18} /></linearGradient>
        <mask id={`${id}m`} maskUnits="userSpaceOnUse" x={0} y={0} width={width} height={bottom}><path d={body} fill={`url(#${id}g)`} /></mask>
        <clipPath id={`${id}o`}><rect x={-9} y={-99} width={width + 18} height={Math.max(0, flood + 99)} /></clipPath><clipPath id={`${id}u`}><rect x={-9} y={flood} width={width + 18} height={Math.max(0, bottom - flood + 9)} /></clipPath>
      </defs>
      <g mask={`url(#${id}m)`}><rect y={over} width={width} height={bottom - over} fill="url(#lights-water)" />{over > 0 && <rect width={width} height={over} fill="url(#lights-hot)" />}</g>
      <path className="came" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}u)`} /><path className="came over" d={line} strokeWidth={thick * unit} clipPath={`url(#${id}o)`} />
    </g>
  );
}
