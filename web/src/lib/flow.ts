import type { Map as Chart } from "maplibre-gl";

/** A stretch of river, from its source to its mouth, and the gauge that tells how it is there. */
type Line = { x: Float64Array; y: Float64Array; size: number; gauge: Int32Array };
export type Spot = { lon: number; lat: number; river: string; /** cm per hour */ speed: number };

const across = (lon: number) => (lon + 180) / 360, down = (lat: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI);
const FAR = 0.0025; // about 80 km on this scale: farther than that a gauge says nothing about the water

/** The moving water: short strokes that go down the rivers on a canvas of their own, so that the map itself is never drawn again for them.
 * Where the gauges say the river is rising they are longer and faster. */
export class Stream {
  private canvas = document.createElement("canvas"); private pen = this.canvas.getContext("2d")!; private lines: Line[] = [];
  private paths: { path: Path2D; size: number; rising: boolean }[] = []; private frame = 0; private last = 0; private gone = false; private unit = 1;

  constructor(private map: Chart) {
    this.canvas.className = "stream"; this.canvas.setAttribute("aria-hidden", "true");
    map.getCanvas().after(this.canvas);
    map.on("move", this.build); map.on("resize", this.build);
    this.frame = requestAnimationFrame(this.draw);
  }

  /** The rivers of the map, and the gauges that say which way the water goes. */
  set(rivers: GeoJSON.Feature[], spots: Spot[]) {
    const plain = (name: string) => name.replace(/^(Rio|Arroio) /, "").toLowerCase(), at = spots.map((s) => ({ x: across(s.lon), y: down(s.lat), river: plain(s.river), rising: s.speed > 1.5 }));
    this.lines = rivers.flatMap((f) => {
      const g = f.geometry, parts = g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : [], name = plain(f.properties?.n ?? ""), mine = at.filter((s) => s.river === name);
      return parts.map((part): Line => {
        const x = Float64Array.from(part, (c) => across(c[0])), y = Float64Array.from(part, (c) => down(c[1]));
        const gauge = Int32Array.from(x, (one, i) => { let best = FAR, up = 0; for (const s of mine) { const far = Math.hypot(s.x - one, s.y - y[i]); if (far < best) { best = far; up = Number(s.rising); } } return up; });
        return { x, y, size: f.properties?.s ?? 3, gauge };
      });
    });
    this.build();
  }

  stop() { this.gone = true; cancelAnimationFrame(this.frame); this.map.off("move", this.build); this.map.off("resize", this.build); this.canvas.remove(); }

  /** The map has no turn and no tilt, so two points say where all the others are. Points closer than two pixels are left out. */
  private build = () => {
    const { clientWidth: w, clientHeight: h } = this.map.getContainer(), dense = Math.min(devicePixelRatio, 2);
    if (this.canvas.width !== Math.round(w * dense) || this.canvas.height !== Math.round(h * dense)) { this.canvas.width = Math.round(w * dense); this.canvas.height = Math.round(h * dense); }
    this.unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16;
    const a = this.map.project([-57, -33]), b = this.map.project([-50, -28]), kx = (b.x - a.x) / (across(-50) - across(-57)), ky = (b.y - a.y) / (down(-28) - down(-33)), ox = a.x - across(-57) * kx, oy = a.y - down(-33) * ky, near = this.map.getZoom() > 8.6;
    const made = new Map<string, { path: Path2D; size: number; rising: boolean }>();
    for (const line of this.lines) {
      if (line.size === 3 && !near) continue;
      let px = 0, py = 0, on = false, kind = "";
      for (let i = 0; i < line.x.length; i++) {
        const x = line.x[i] * kx + ox, y = line.y[i] * ky + oy;
        if (x < -80 || y < -80 || x > w + 80 || y > h + 80) { on = false; continue; }
        const next = `${line.size}${line.gauge[i]}`;
        if (on && next === kind && Math.abs(x - px) + Math.abs(y - py) < 2.5) continue;
        let one = made.get(next);
        if (!one) made.set(next, (one = { path: new Path2D(), size: line.size, rising: line.gauge[i] === 1 }));
        if (on && next === kind) one.path.lineTo(x, y);
        else { one.path.moveTo(on ? px : x, on ? py : y); if (on) one.path.lineTo(x, y); }
        px = x; py = y; on = true; kind = next;
      }
    }
    this.paths = [...made.values()];
    this.last = 0;
  };

  private draw = (now: number) => {
    if (this.gone) return;
    this.frame = requestAnimationFrame(this.draw);
    if (now - this.last < 32) return;
    this.last = now;
    const { pen, unit } = this, dense = Math.min(devicePixelRatio, 2), close = this.map.getZoom() > 11 ? 1.7 : 1;
    pen.setTransform(1, 0, 0, 1, 0, 0); pen.clearRect(0, 0, this.canvas.width, this.canvas.height); pen.setTransform(dense, 0, 0, dense, 0, 0); pen.lineCap = "round";
    for (const { path, size, rising } of this.paths) {
      const dash = (rising ? 15 : 7) * unit * close, gap = (rising ? 26 : 42) * unit * close;
      pen.setLineDash([dash, gap]); pen.lineDashOffset = -((now / 1000) * (rising ? 34 : 11) * unit * close) % (dash + gap);
      pen.lineWidth = (size === 1 ? 1.7 : size === 2 ? 1.2 : 0.8) * unit * close; pen.strokeStyle = rising ? "rgb(255 255 255 / 0.95)" : size === 3 ? "rgb(169 211 226 / 0.45)" : "rgb(205 232 242 / 0.7)";
      pen.stroke(path);
    }
  };
}
