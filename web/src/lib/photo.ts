import type { Map as Chart } from "maplibre-gl";

/** The land as the satellites see it: the photos of a whole year put together so that no cloud is left, ten metres a point. It lies under the
 * water and the streets, which are drawn over it as always. It is a common year and not the flood of now, and the map has to say so.
 * Sentinel-2 cloudless by EOX, free for a site that sells nothing (CC BY-NC-SA 4.0), with its credit in sight. */
export const YEAR = 2025;
const TILES = `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-${YEAR}_3857/default/g`, SIDE = 256, LAST = 14, FIRST = 6;
type Goal = { lon: number; lat: number; zoom: number };
type Sheet = { z: number; x: number; y: number; box: HTMLDivElement; tiles: Map<string, HTMLImageElement> };
const lonOf = (x: number, z: number) => (x / 2 ** z) * 360 - 180, latOf = (y: number, z: number) => (Math.atan(Math.sinh(Math.PI * (1 - (2 * y) / 2 ** z))) * 180) / Math.PI;
const xOf = (lon: number, z: number) => ((lon + 180) / 360) * 2 ** z, yOf = (lat: number, z: number) => ((1 - Math.asinh(Math.tan((lat * Math.PI) / 180)) / Math.PI) / 2) * 2 ** z;

const urlOf = (z: number, x: number, y: number) => `${TILES}/${z}/${y}/${x}.jpg`, sheetAt = (zoom: number) => Math.min(LAST, Math.max(FIRST, Math.round(zoom + 1)));
/** Who pays for each megabyte, or has a slow line, gets the photo only when they ask for it: in a flood the line is needed for the rest. */
const isScarce = () => { const line = (navigator as { connection?: { saveData?: boolean; effectiveType?: string } }).connection; return !!line?.saveData || /2g|3g/.test(line?.effectiveType ?? ""); };

export class Photo {
  private box = document.createElement("div"); private sheets: Sheet[] = []; private on = false; private late = 0; private at = 0; /** Tiles that did not come: a few are asked again, and a service that is down is left alone. */ private lost = 0;
  /** Tiles that were asked before they are needed. */ private ahead = new Map<string, HTMLImageElement>(); private soon = 0;
  constructor(private map: Chart, before: HTMLElement) {
    this.box.className = "photo"; this.box.setAttribute("aria-hidden", "true"); before.after(this.box);
    map.on("move", this.follow); map.on("moveend", this.fill); map.on("moveend", this.rest); map.on("resize", this.fill); this.rest();
  }
  show(on: boolean) { this.on = on; this.lost = 0; this.box.classList.toggle("on", on); if (on) { this.follow(); this.fill(); } }
  stop() { this.on = false; clearTimeout(this.late); clearTimeout(this.soon); this.map.off("moveend", this.rest); this.map.off("move", this.follow); this.map.off("moveend", this.fill); this.map.off("resize", this.fill); this.box.remove(); }

  /** With the photo off, what is on the screen is asked in silence once the reader has stopped there, so that the button answers at once. */
  private rest = () => { clearTimeout(this.soon); if (!this.on && !isScarce()) this.soon = window.setTimeout(() => { if (this.map.isMoving()) return; const { lng, lat } = this.map.getCenter(); this.ready({ lon: lng, lat, zoom: this.map.getZoom() }, "low"); }, 1200); };
  /** Asks for the tiles of a view that is not there yet. With the photo on, a town is asked when the map leaves for it. */
  heading(goal: Goal) { if (this.on) this.ready(goal, "auto"); }
  private ready({ lon, lat, zoom }: Goal, hurry: "low" | "auto") {
    const z = sheetAt(zoom), side = 2 * SIDE * 2 ** (zoom - z), { clientWidth: w, clientHeight: h } = this.map.getContainer(), pad = this.map.getPadding();
    const left = ((pad.left ?? 0) + w - (pad.right ?? 0)) / 2, top = ((pad.top ?? 0) + h - (pad.bottom ?? 0)) / 2, x = xOf(lon, z), y = yOf(lat, z), there = this.sheets.find((s) => s.z === z);
    if (this.ahead.size > 240) this.ahead.clear();
    for (let i = Math.floor(x - left / side); i <= Math.floor(x + (w - left) / side); i++) for (let j = Math.max(0, Math.floor(y - top / side)); j <= Math.min(2 ** z - 1, Math.floor(y + (h - top) / side)); j++) {
      const url = urlOf(z, i, j); if (this.ahead.has(url) || there?.tiles.has(`${i}/${j}`)) continue;
      const one = new Image(); one.fetchPriority = hurry; one.onerror = () => this.ahead.delete(url); one.src = url; this.ahead.set(url, one);
    }
  }

  /** Every sheet goes with the map; the tiles inside it stay where they are. */
  private follow = (moved?: { originalEvent?: unknown }) => {
    if (!this.on) return;
    const zoom = this.map.getZoom();
    for (const s of this.sheets) { const p = this.map.project([lonOf(s.x, s.z), latOf(s.y, s.z)]); s.box.style.transform = `translate(${p.x}px, ${p.y}px) scale(${2 ** (zoom + 1 - s.z)})`; }
    // A long drag asks for its tiles on the way; a flight to another town only when it gets there.
    if (moved?.originalEvent && performance.now() - this.at > 350 && Math.abs(zoom + 1 - (this.sheets.at(-1)?.z ?? 99)) < 1) this.fill();
  };

  /** The tiles in sight. Those of another zoom wait under the new ones until these are there. */
  private fill = () => {
    const zoom = this.map.getZoom(); if (!this.on) return;
    this.at = performance.now();
    const z = sheetAt(zoom), b = this.map.getBounds(), many = 2 ** z;
    const [x0, x1, y0, y1] = [xOf(b.getWest(), z), xOf(b.getEast(), z), yOf(b.getNorth(), z), yOf(b.getSouth(), z)].map(Math.floor);
    let sheet = this.sheets.find((s) => s.z === z);
    if (!sheet) { sheet = { z, x: x0, y: y0, box: document.createElement("div"), tiles: new Map() }; this.box.append(sheet.box); }
    this.sheets = [...this.sheets.filter((s) => s !== sheet), sheet]; this.box.append(sheet.box);
    for (let x = x0; x <= x1; x++) for (let y = y0; y <= y1; y++) {
      const key = `${x}/${y}`; if (sheet.tiles.has(key) || y < 0 || y >= many) continue;
      const url = urlOf(z, x, y), early = this.ahead.get(url), one = early ?? new Image(), mine = sheet; this.ahead.delete(url); one.alt = ""; one.decoding = "async"; one.draggable = false; one.style.left = `${(x - sheet.x) * SIDE}px`; one.style.top = `${(y - sheet.y) * SIDE}px`;
      one.onload = () => one.classList.add("in"); one.onerror = () => { mine.tiles.delete(key); one.remove(); if (this.lost++ < 6) setTimeout(this.fill, 1500); };
      if (!early) one.src = url; else if (one.complete && one.naturalWidth) one.classList.add("in");
      sheet.tiles.set(key, one); sheet.box.append(one);
    }
    for (const [key, one] of sheet.tiles) { const [x, y] = key.split("/").map(Number); if (x < x0 - 6 || x > x1 + 6 || y < y0 - 6 || y > y1 + 6) { one.remove(); sheet.tiles.delete(key); } }
    this.tidy();
    const p = this.map.project([lonOf(sheet.x, z), latOf(sheet.y, z)]); sheet.box.style.transform = `translate(${p.x}px, ${p.y}px) scale(${2 ** (zoom + 1 - z)})`;
  };
  /** The old tiles go away when the new ones are all there, or have taken too long. */
  private tidy(left = 4) {
    clearTimeout(this.late); this.late = window.setTimeout(() => {
      if (left && [...(this.sheets.at(-1)?.tiles.values() ?? [])].some((one) => !one.classList.contains("in"))) { this.tidy(left - 1); return; }
      for (const s of this.sheets.splice(0, this.sheets.length - 1)) s.box.remove();
    }, 2000);
  }
}
