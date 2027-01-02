import type { Map as Chart } from "maplibre-gl";
import DEPTH from "./depth.json";

/** All the water of the map, on a canvas of its own: the map itself is never drawn again for it.
 * From far the rivers are ribbons; in a town the water has the shape of the land and rises over it, coming from where the river comes. */

type Fact = { box: number[]; base: number; top: number; /** The lowest outline under the flood level, where there is one. */ low?: number; size: number[]; metres: number };
export const FACTS = DEPTH as Record<string, Fact>;
/** From this zoom on the water lies under the streets and the buildings; before it, over the land. */
export const UNDER = 10.3;
export type Reading = { lon: number; lat: number; river: string; /** cm per hour */ speed: number };
export type Pool = { slug: string; /** The level on screen, in cm; null when nothing is known. */ cm: number | null; /** The drawn level it settles on: the next one up. */ rest: number | null; /** How far the forecast goes. */ next: number | null };

const across = (lon: number) => (lon + 180) / 360, down = (lat: number) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI);
const X0 = across(-53.5), Y0 = down(-30.3), FAR = 0.0025; // about 80 km: farther than that a gauge says nothing about the water
const MID = [across(-53.4) - X0, down(-28.9) - Y0]; // the high land where the waters part
const STEP = 0.05, PAST = 64; // the level of the last three seconds, so that each spot can be late by its own time

const HEAD = "#version 300 es\nprecision highp float;\n";
const RIBBON = [`${HEAD}
in vec2 at; in vec2 out_; in vec4 told; // told: along, side, size, rising
in float part; uniform vec2 scale, shift, view; uniform float near, unit, shown; out vec4 v; out float half_, came;
void main() {
  float s = told.z, wide = s < 1.5 ? mix(2.7, 8.0, near) : s < 2.5 ? mix(1.5, 5.0, near) : mix(.8, 3.0, near);
  came = smoothstep(0., .55, shown * 1.75 - part * .85 - (s - 1.) * .17); // they come up together, from the high land in the middle out to the borders, the great ones first
  half_ = wide * unit * (told.w > .5 ? 1.2 : 1.) * .5 * mix(.35, 1., came) + 1.; v = told;
  vec2 p = at * scale + shift + out_ * told.y * half_;
  gl_Position = vec4(p.x / view.x * 2. - 1., 1. - p.y / view.y * 2., 0, 1);
}`, `${HEAD}
in vec4 v; in float half_, came; uniform sampler2D noise; uniform float time, octave, mixed, fade, unit, close; out vec4 color;
float band(float along, float side, float speed) { // quicker in the middle of the river than along its banks
  float drag = 1. - .45 * side * side, seed = v.z * .37;
  float a = texture(noise, vec2(along / (300. * unit) - time * speed * drag, side * .06 + seed)).r, b = texture(noise, vec2(along / (150. * unit) - time * speed * 1.7 * drag, side * .09 + seed + .5)).g;
  return a * .62 + b * .38;
}
void main() {
  float inside = (1. - abs(v.y)) * half_, edge = smoothstep(0., 1.3, inside), rising = v.w, speed = mix(.03, .075, rising);
  float n = mix(band(v.x * octave, v.y, speed), band(v.x * octave * 2., v.y, speed), mixed); n = clamp((n - .5) * 2.6 + .5, 0., 1.);
  float size = v.z < 1.5 ? 1. : v.z < 2.5 ? .8 : .55, light = smoothstep(.42, 1.1, n), dark = smoothstep(.55, .0, n);
  vec3 body = mix(vec3(.098, .14, .16), vec3(.148, .218, .25), size) * mix(1., 1.35, rising);
  vec3 c = body * (1. - .5 * dark) + vec3(.235, .305, .33) * light * mix(.55, 1.05, rising) * size;
  float a = edge * came * fade * (v.z > 2.5 ? mix(.38, .85, close) : v.z > 1.5 ? .92 : 1.); color = vec4(c * a, a);
}`];
const FLOOD = [`${HEAD}
in vec2 at; uniform vec4 where_; uniform vec2 view; out vec2 uv;
void main() { uv = at; vec2 p = where_.xy + at * where_.zw; gl_Position = vec4(p.x / view.x * 2. - 1., 1. - p.y / view.y * 2., 0, 1); }`, `${HEAD}
in vec2 uv; uniform sampler2D depth, arrive, noise, bank; uniform float hist[${PAST}]; uniform float lag, rem, time, fade, span, next, tile, ahead; uniform vec2 metres; out vec4 color;
float level(float ago) { float i = clamp((ago + ${STEP} - rem) / ${STEP}, 0., ${PAST - 2}.); int k = int(i); return mix(hist[k], hist[k + 1], fract(i)); }
float line(vec2 p, vec2 way, float reach) { float n = 0.; for (int i = -3; i <= 3; i++) n += texture(noise, p + way * (float(i) * reach)).r; return n / 7.; }
// The land between two spots, as a smooth surface (a cubic spline in four readings).
float land(vec2 at) {
  vec2 size = vec2(textureSize(depth, 0)), p = at * size - .5, f = fract(p), i = p - f, f2 = f * f, f3 = f2 * f, a = (1. - f) * (1. - f) * (1. - f) / 6., b = (4. - 6. * f2 + 3. * f3) / 6., c = (1. + 3. * f + 3. * f2 - 3. * f3) / 6., d = f3 / 6.;
  vec2 g0 = a + b, g1 = c + d, h0 = (i - .5 + b / g0) / size, h1 = (i + 1.5 + d / g1) / size;
  return g0.y * (g0.x * texture(depth, h0).r + g1.x * texture(depth, vec2(h1.x, h0.y)).r) + g1.y * (g0.x * texture(depth, vec2(h0.x, h1.y)).r + g1.x * texture(depth, h1).r);
}
void main() {
  vec3 t = texture(depth, uv).rgb * 255.; float z = max(0., (land(uv) * 255. - 1.) / 249.), river = texture(bank, uv).r, rim_ = (river - .5) / max(length(vec2(dFdx(river), dFdy(river))), 1e-5), wait = texture(arrive, uv).r * lag;
  float up = level(wait), now = up + .0025, was = level(wait + .45) + .0025, slope = max(length(vec2(dFdx(now - z), dFdy(now - z))), 9e-4);
  vec2 flow = (t.gb - 127.5) / 127.; flow.y = -flow.y; float speed = length(flow); vec2 way = flow / max(speed, 1e-3), p = uv * metres / tile;
  float far = max(speed, .16) * .16, one = fract(time / 7.), two = fract(time / 7. + .5), w = abs(2. * one - 1.);
  float n = mix(line(p - way * far * (one - .5), way, .027), line(p + .37 - way * far * (two - .5), way, .027), w);
  n = clamp((n - .5) * 3. / sqrt(w * w + (1. - w) * (1. - w)) + .5, 0., 1.);
  float moving = clamp((now - was) * 30., -1., 1.), lap = (texture(noise, p * .5 + time * .008).g - .5) * (1.4 + 7. * abs(moving)); // the shore laps, and more while the water moves
  float d = (now - z) / slope + mix(max(lap, 0.), lap, min(1., abs(moving) * 8.)), bed = smoothstep(-.8, .8, rim_), wet = max(smoothstep(-.7, .7, d) * smoothstep(.0, .003, up), bed), cm = max(now - z, 0.) * span;
  float deep = max(1. - exp(-cm / 230.), bed);
  vec3 c = mix(vec3(.09, .138, .16), vec3(.138, .212, .245), deep);
  float light = smoothstep(.45, 1.1, n), dark = smoothstep(.55, .0, n), run = .25 + .75 * speed;
  c = c * (1. - .42 * dark * run) + vec3(.26, .34, .365) * light * run * mix(.4, .72, bed);
  vec2 px = vec2(dFdx(uv).x, dFdy(uv).y) * 1.6; float dry = 0.; // a real shore has dry land beside it, a step under the water has not
  for (int i = 0; i < 4; i++) { vec2 side = i < 2 ? vec2(px.x * float(i * 2 - 1), 0) : vec2(0, px.y * float(i * 2 - 5)); dry = max(dry, smoothstep(.0, .004, (texture(depth, uv + side).r * 255. - 1.) / 249. - now + .002)); }
  float shore = dry * smoothstep(2.1, .2, abs(d - .9)) * (1. - bed) * smoothstep(.0, .004, up); c = mix(c, vec3(.50, .59, .625), shore * .75);
  float foam = smoothstep(15. * abs(moving) + 1., 0., d) * mix(.35, 1., smoothstep(.3, .7, texture(noise, p * .8 - way * time * .04).r)) * smoothstep(.03, .3, moving) * (1. - bed); c = mix(c, vec3(.9, .95, .98), foam * .5);
  float a = wet * mix(.86, .97, deep); vec4 out_ = vec4(c * a, a);
  if (next > 0.) { // where the forecast says the water can go: lines that walk from the shore to the limit
    float n2 = next, e = (n2 - z) / slope, in_ = smoothstep(-.7, .7, e) * (1. - wet), room = clamp((z - now) / max(n2 - now, .001), 0., 1.);
    float steps = room * 5. - time * .32, wave = pow(fract(steps), 5.) * smoothstep(0., 1.5, d + 400.);
    float b = in_ * (.17 + .42 * wave * (1. - .55 * room) + .75 * smoothstep(1.9, .3, abs(e - .8))) * ahead; out_ += vec4(vec3(1., .2, .27) * b, b) * (1. - a);
  }
  // The flood is back in its bed before the picture ends, and there the bed becomes the river of the state.
  vec2 end = smoothstep(vec2(0), vec2(.03), uv) * smoothstep(vec2(1), vec2(.97), uv); color = out_ * fade * end.x * end.y;
}`];
/** A line without the bends that nobody can see (Douglas and Peucker). */
function simpler(line: number[][], rough: number): number[][] {
  if (!rough || line.length < 3) return line;
  const keep = new Uint8Array(line.length), left = [[0, line.length - 1]]; keep[0] = keep[line.length - 1] = 1;
  while (left.length) {
    const [a, b] = left.pop()!, [x, y] = line[a], dx = line[b][0] - x, dy = line[b][1] - y, long = Math.hypot(dx, dy); let most = rough, at = 0;
    for (let i = a + 1; i < b; i++) { const far = long ? Math.abs((line[i][0] - x) * dy - (line[i][1] - y) * dx) / long : Math.hypot(line[i][0] - x, line[i][1] - y); if (far > most) { most = far; at = i; } }
    if (at) { keep[at] = 1; left.push([a, at], [at, b]); }
  }
  return line.filter((_, i) => keep[i]);
}

type Program = { use: WebGLProgram; at: Record<string, WebGLUniformLocation | null> };
type Held = { slug: string; level: number; speed: number; goal: number; rest: number | null; touched: number; past: Float32Array; filled: boolean; next: number; ahead: number; fade: number; gone: boolean; asked: boolean; maps?: WebGLTexture[] };

/** What wakes the water up, and for how long it runs after that. */
const STIRS = ["pointermove", "pointerdown", "wheel", "keydown"], AWAKE = 9000;

export class Water {
  private canvas = document.createElement("canvas"); private gl: WebGL2RenderingContext; private ribbon: Program; private flood: Program;
  private noise: WebGLTexture; private quad: WebGLVertexArrayObject; private strips: { from: number; strip: WebGLVertexArrayObject; count: number; buffers: WebGLBuffer[] }[] = [];
  private pools = new Map<string, Held>(); private frame = 0; private last = 0; private rem = 0; private over = false; private open = 0; private wanted = false; private lost = false;
  private clock = 0; private pace = 1; private until = 0; private unit = 1; private budget: number; private slow = 0; private beat = 0; private shown = true; private due = true;

  /** Throws where the browser has no WebGL 2: the map then draws its own still water. `onLost` is for when the graphics card gives up later. */
  constructor(private map: Chart, private still: boolean, private light: boolean, onLost: () => void) {
    const gl = this.canvas.getContext("webgl2", { premultipliedAlpha: true, antialias: false, depth: false, stencil: false, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL 2");
    this.gl = gl; this.canvas.className = "stream"; this.canvas.setAttribute("aria-hidden", "true");
    this.ribbon = this.program(RIBBON); this.flood = this.program(FLOOD);
    this.noise = this.grain(); this.quad = gl.createVertexArray()!; gl.bindVertexArray(this.quad);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    this.canvas.addEventListener("webglcontextlost", () => { if (this.lost) return; this.lost = true; this.stop(); onLost(); });
this.budget = light ? 2.6e5 : 1.2e6;
    map.getCanvas().before(this.canvas); map.on("render", this.follow); for (const kind of STIRS) document.addEventListener(kind, this.stir, { passive: true }); this.wake();
  }

  private program([vertex, fragment]: string[]): Program {
    const { gl } = this, use = gl.createProgram()!;
    for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) { const s = gl.createShader(kind)!; gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(use, s); }
    ["at", "out_", "told", "part"].forEach((name, i) => gl.bindAttribLocation(use, i, name)); gl.linkProgram(use);
    if (!gl.getProgramParameter(use, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(use) ?? gl.getAttachedShaders(use)!.map((s) => gl.getShaderInfoLog(s)).join());
    const at: Program["at"] = {}; for (let i = 0; i < gl.getProgramParameter(use, gl.ACTIVE_UNIFORMS); i++) { const name = gl.getActiveUniform(use, i)!.name.replace("[0]", ""); at[name] = gl.getUniformLocation(use, name); }
    return { use, at };
  }

  /** Two soft noises that repeat without a seam. */
  private grain() {
    const { gl } = this, size = 256, all = new Uint8Array(size * size * 4); let seed = 7;
    const rand = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    [40, 64].forEach((cells, k) => {
      const grid = Float32Array.from({ length: cells * cells }, rand), ease = (t: number) => t * t * (3 - 2 * t);
      for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) { const u = (x / size) * cells, v = (y / size) * cells, i = Math.floor(u), j = Math.floor(v), a = ease(u - i), b = ease(v - j), g = (p: number, q: number) => grid[(q % cells) * cells + (p % cells)]; all[(y * size + x) * 4 + k] = 255 * ((g(i, j) * (1 - a) + g(i + 1, j) * a) * (1 - b) + (g(i, j + 1) * (1 - a) + g(i + 1, j + 1) * a) * b); }
    });
    const texture = gl.createTexture()!; gl.bindTexture(gl.TEXTURE_2D, texture); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, size, size, 0, gl.RGBA, gl.UNSIGNED_BYTE, all); gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); return texture;
  }

  /** The rivers of the state, and the gauges that say where the water is going up. Seen from far they have fewer bends. */
  set(rivers: GeoJSON.Feature[], readings: Reading[]) {
    if (this.lost) return;
    const { gl } = this; for (const { strip, buffers } of this.strips) { gl.deleteVertexArray(strip); for (const b of buffers) gl.deleteBuffer(b); }
    this.strips = [[8.2, 0], [0, 7e-6]].map(([from, rough]) => ({ from, ...this.lay(rivers, readings, rough) })); this.wake();
  }

  private lay(rivers: GeoJSON.Feature[], readings: Reading[], rough: number) {
    const { gl } = this, plain = (name: string) => name.replace(/^(Rio|Arroio) /, "").toLowerCase(), at = readings.map((s) => ({ x: across(s.lon) - X0, y: down(s.lat) - Y0, river: plain(s.river), rising: s.speed > 1.5 }));
    const points: number[] = [], index: number[] = [];
    for (const f of [...rivers].sort((a, b) => b.properties!.s - a.properties!.s)) {
      const g = f.geometry, mine = at.filter((s) => s.river === plain(f.properties?.n ?? "")), size = f.properties?.s ?? 3;
      for (const part of g.type === "LineString" ? [g.coordinates] : g.type === "MultiLineString" ? g.coordinates : []) {
        const line = simpler(part.map((c) => [across(c[0]) - X0, down(c[1]) - Y0]).filter((p, i, all) => !i || p[0] !== all[i - 1][0] || p[1] !== all[i - 1][1]), rough), first = points.length / 9; let along = 0;
        if (line.length < 2) continue;
        line.forEach(([x, y], i) => {
          const a = line[Math.max(0, i - 1)], b = line[Math.min(line.length - 1, i + 1)], long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; if (i) along += Math.hypot(x - line[i - 1][0], y - line[i - 1][1]);
          let near = FAR, up = 0; for (const s of mine) { const far = Math.hypot(s.x - x, s.y - y); if (far < near) { near = far; up = Number(s.rising); } }
          for (const side of [-1, 1]) points.push(x, y, -(b[1] - a[1]) / long, (b[0] - a[0]) / long, along * 512, side, size, up, Math.hypot(x - MID[0], y - MID[1]) / 0.0118);
          if (i) { const k = first + i * 2; index.push(k - 2, k - 1, k, k - 1, k + 1, k); }
        });
      }
    }
    const strip = gl.createVertexArray()!, buffers = [gl.createBuffer()!, gl.createBuffer()!]; gl.bindVertexArray(strip);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffers[0]); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(points), gl.STATIC_DRAW); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, buffers[1]); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(index), gl.STATIC_DRAW);
    [[0, 2, 0], [1, 2, 8], [2, 4, 16], [3, 1, 32]].forEach(([i, n, from]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 36, from); });
    gl.bindVertexArray(null); return { strip, count: index.length, buffers };
  }

  /** Whether the rivers of the whole state are on the map; from close they always are. */
  rivers(on: boolean) { this.wanted = on; this.wake(); }
  /** The water of the towns. One that leaves the list drains away. */
  show(list: Pool[]) {
    for (const held of this.pools.values()) held.gone = !list.some((p) => p.slug === held.slug);
    for (const { slug, cm, rest, next } of list) {
      const fact = FACTS[slug]; if (!fact) continue;
      const part = (v: number | null) => (v === null ? 0 : Math.min(1, Math.max(0, (v - fact.base) / (fact.top - fact.base))));
      let held = this.pools.get(slug);
      if (!held) this.pools.set(slug, (held = { slug, level: 0, speed: 0, goal: 0, rest: null, touched: 0, past: new Float32Array(PAST), filled: false, next: 0, ahead: 0, fade: 0, gone: false, asked: false }));
      const goal = rest === null && (cm === null || cm < fact.base) ? 0 : part(cm); // Under the first outline the water goes back to its bed: what is there is only the way between the two.
      const calm = rest !== null ? part(rest) : cm !== null && cm >= (fact.low ?? Infinity) ? null : 0;
      if (goal !== held.goal || calm !== held.rest) held.touched = performance.now();
      held.goal = goal; held.rest = calm; held.gone = false; held.next = next === null ? 0 : part(next);
    }
    this.wake();
  }

  stop() { cancelAnimationFrame(this.frame); for (const kind of STIRS) document.removeEventListener(kind, this.stir); this.map.off("render", this.follow); this.canvas.remove(); if (!this.lost) { this.lost = true; this.gl.getExtension("WEBGL_lose_context")?.loseContext(); } }

  private async load(held: Held) {
    held.asked = true;
    const picture = async (name: string) => createImageBitmap(await (await fetch(`/map/${held.slug}/${name}.webp`)).blob(), { colorSpaceConversion: "none", premultiplyAlpha: "none" });
    try {
      const all = await Promise.all(["depth", "arrive", "bed"].map(picture)); if (this.lost) return;
      const { gl } = this, put = (image: ImageBitmap) => { const t = gl.createTexture()!; gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image); for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); image.close(); return t; };
      held.maps = all.map(put); held.touched = performance.now(); this.wake();
    } catch { setTimeout(() => { held.asked = false; }, 8000); }
  }

  private follow = () => { if (!this.lost) { this.draw(performance.now()); if (this.map.isMoving()) this.wake(false); } };
  /** With nobody at the panel the current slows down and stops, and from then on not one picture is drawn. */
  private stir = () => { if (this.shown && !this.still) this.wake(false); };
  private wake = (due = true) => { this.due ||= due; this.until = performance.now() + AWAKE; if (!this.frame && !this.lost) { this.beat = 0; this.frame = requestAnimationFrame(this.tick); } };
  private tick = (now: number) => {
    this.frame = 0; if (this.lost) return;
    const busy = [...this.pools.values()].some((p) => (p.maps && !this.calm(p)) || (p.asked && !p.maps)) || this.open !== Number(this.wanted), gap = this.beat ? now - this.beat : 0; this.beat = now;
    if (now - this.last >= (busy ? 30 : this.light ? 60 : 40)) { this.due = false; this.draw(now); }
    // A machine that cannot keep up gets a softer picture, and then one that stands still.
    if (gap > 0 && this.shown) { this.slow = this.slow * 0.98 + Math.min(gap, 100) * 0.02; if (this.slow > 30) { this.slow = 12; if (this.budget > 1.3e5) this.budget *= 0.55; else this.light = this.still = true; } }
    if (busy || this.due || (this.shown && !this.still && (this.pace > 0 || now < this.until))) this.frame = requestAnimationFrame(this.tick);
  };
  private calm = (p: Held) => (p.filled && Math.abs(p.level - p.past[PAST - 1]) < 0.0005 && Math.abs(p.speed) < 0.0005 && p.fade > 0.99 && (!p.next || p.ahead === 1)) || p.fade === 0;

  /** The surface follows the river as something heavy: it gains speed, arrives and settles. */
  private advance(dt: number, now: number) {
    this.rem += dt; const { still } = this;
    while (this.rem >= STEP) {
      this.rem -= STEP;
      for (const p of this.pools.values()) {
        if (!p.maps) continue;
        // On a level that is not drawn the water rests on the next one: too little would be the dangerous mistake.
        const goal = p.rest !== null && now - p.touched > 420 ? p.rest : p.goal;
        if (still) { p.level = goal; p.past.fill(goal); } else { p.speed += ((goal - p.level) * 11 - p.speed * 6.2) * STEP; p.level = Math.max(0, p.level + p.speed * STEP); p.past.copyWithin(1, 0, PAST - 1); }
        p.past[0] = p.level; if (!p.filled && Math.abs(p.past[PAST - 1] - goal) < 0.002 && Math.abs(p.level - goal) < 0.002) p.filled = true;
      }
    }
  }

  private draw(now: number) {
    const { gl, map } = this, { clientWidth: w, clientHeight: h } = map.getContainer(), dense = Math.min(devicePixelRatio, 1.5, Math.sqrt(this.budget / Math.max(1, w * h))), dt = this.last ? Math.min(0.1, (now - this.last) / 1000) : 0.016, zoom = map.getZoom();
    this.last = now; this.advance(dt, now); this.pace = Math.min(1, Math.max(0, this.pace + (now < this.until ? dt / 0.5 : -dt / 1.6))); this.clock = (this.clock + dt * this.pace * this.pace * (3 - 2 * this.pace)) % 3600;
    // From far, with the rivers off and no water near, there is nothing to show: the canvas is not even there.
    const shown = this.open > 0 || this.wanted || zoom > 8.6; if (shown !== this.shown) { this.shown = shown; this.canvas.style.display = shown ? "" : "none"; } if (!shown && [...this.pools.values()].every((p) => p.fade === 0 && !p.gone)) return;
    const width = Math.round(w * dense), height = Math.round(h * dense); if (this.canvas.width !== width || this.canvas.height !== height) { this.canvas.width = width; this.canvas.height = height; this.unit = parseFloat(getComputedStyle(document.documentElement).fontSize) / 16; }
    const over = zoom < UNDER; if (over !== this.over) { this.over = over; this.canvas.classList.toggle("over", over); }
    gl.viewport(0, 0, width, height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    // No turn and no tilt: two points say where all the others are.
    const a = map.project([-57, -33]), b = map.project([-50, -28]), kx = (b.x - a.x) / (across(-50) - across(-57)), ky = (b.y - a.y) / (down(-28) - down(-33)), ox = a.x - across(-57) * kx, oy = a.y - down(-33) * ky;
    const time = this.still ? 1.6 : this.clock, unit = this.unit, close = Math.min(1, Math.max(0, (zoom - 8.9) / 1.1));
    const goal = Number(this.wanted); this.open = this.still ? goal : goal > this.open ? Math.min(1, this.open + dt / 2.4) : Math.max(goal, this.open - dt / 0.7);
    const ease = this.open * this.open * (3 - 2 * this.open), fade = Math.max(close, this.wanted ? 1 : ease), grown = this.wanted ? Math.max(close, ease) : 1;
    const line = this.strips.find((s) => zoom >= s.from);
    if (line?.count && fade > 0) {
      const { use, at } = this.ribbon, octave = Math.log2(kx / 512); gl.useProgram(use); gl.bindVertexArray(line.strip); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.noise); gl.uniform1i(at.noise, 0);
      gl.uniform2f(at.scale, kx, ky); gl.uniform2f(at.shift, X0 * kx + ox, Y0 * ky + oy); gl.uniform2f(at.view, w, h); gl.uniform1f(at.near, Math.min(1, Math.max(0, (zoom - 6) / 6))); gl.uniform1f(at.unit, unit);
      gl.uniform1f(at.time, time); gl.uniform1f(at.octave, 2 ** Math.floor(octave)); gl.uniform1f(at.mixed, Math.max(0, (octave - Math.floor(octave) - 0.6) / 0.4)); gl.uniform1f(at.shown, grown); gl.uniform1f(at.fade, fade);
      gl.uniform1f(at.close, close); gl.drawElements(gl.TRIANGLES, line.count, gl.UNSIGNED_INT, 0);
    }
    gl.bindVertexArray(this.quad);
    for (const p of [...this.pools.values()]) {
      const fact = FACTS[p.slug], x = across(fact.box[0]) * kx + ox, y = down(fact.box[3]) * ky + oy, wide = (across(fact.box[2]) - across(fact.box[0])) * kx, tall = (down(fact.box[1]) - down(fact.box[3])) * ky, sight = zoom > 8.6 && x < w && y < h && x + wide > 0 && y + tall > 0;
      const to = p.gone || !sight ? 0 : 1; p.fade = this.still ? to : Math.min(1, Math.max(0, p.fade + Math.sign(to - p.fade) * dt * 2.2)); p.ahead = this.still || p.next ? Math.min(1, p.ahead + (p.filled ? dt * 0.9 : 0) + Number(this.still)) : 0;
      if (p.gone && p.fade === 0) { p.maps?.forEach((t) => gl.deleteTexture(t)); this.pools.delete(p.slug); continue; }
      if (!sight) { if (p.fade === 0 && !p.gone) { p.filled = false; p.level = p.speed = 0; p.past.fill(0); } continue; }
      if (!p.maps) { if (!p.asked) this.load(p); continue; }
      const { use, at } = this.flood; gl.useProgram(use); [...p.maps, this.noise].forEach((t, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); }); gl.uniform1i(at.depth, 0); gl.uniform1i(at.arrive, 1); gl.uniform1i(at.bank, 2); gl.uniform1i(at.noise, 3);
      gl.uniform4f(at.where_, x, y, wide, tall); gl.uniform2f(at.view, w, h); gl.uniform1fv(at.hist, p.past); gl.uniform1f(at.lag, p.filled ? 0.9 : 2.7); gl.uniform1f(at.rem, this.rem); gl.uniform1f(at.time, time); gl.uniform1f(at.fade, p.fade);
      gl.uniform1f(at.span, fact.top - fact.base); gl.uniform1f(at.next, p.next); gl.uniform1f(at.ahead, p.ahead); gl.uniform1f(at.tile, 3600 * 2 ** Math.max(-3, Math.round(13 - zoom))); gl.uniform2f(at.metres, fact.size[0] * fact.metres, fact.size[1] * fact.metres);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    }
    gl.bindVertexArray(null);
  }
}
