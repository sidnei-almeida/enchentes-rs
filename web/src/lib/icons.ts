import type { Map as Chart } from "maplibre-gl";

type Pen = CanvasRenderingContext2D;
const SIZE = 24, DENSE = 3, DARK = "#0b0d0f";

function draw(paint: (pen: Pen) => void): ImageData {
  const canvas = document.createElement("canvas"); canvas.width = canvas.height = SIZE * DENSE;
  const pen = canvas.getContext("2d")!; pen.scale(DENSE, DENSE); pen.lineCap = "butt"; pen.lineJoin = "miter"; paint(pen);
  return pen.getImageData(0, 0, canvas.width, canvas.height);
}
const line = (path: string, color: string, wide: number, around = 2) => draw((pen) => { const p = new Path2D(path); pen.lineWidth = wide + around; pen.strokeStyle = DARK; pen.stroke(p); pen.lineWidth = wide; pen.strokeStyle = color; pen.stroke(p); });
/** A gauge: where the river is going, brighter the rarer its level is. */
const WAYS = { up: "M5.6 15.2L12 8.8L18.4 15.2", down: "M5.6 8.8L12 15.2L18.4 8.8", still: "M7 12H17" };
/** What serves the town. The same parts as the mark: each one stands on a half disc, but for the cross. No plate behind them. */
const SIGNS: Record<string, string> = {
  school: "M12 3.4L22.4 8.6L12 13.8L1.6 8.6ZM5.8 12.4L12 15.5L18.2 12.4V14.6A6.2 6.2 0 0 1 5.8 14.6Z",
  health: "M8.8 4H15.2V8.8H20V15.2H15.2V20H8.8V15.2H4V8.8H8.8Z",
  fire: "M13 2.4C13.4 6.8 19 8.8 19 14A7 7 0 0 1 5 14C5 11.2 6.3 9.2 7.6 7.4C8.2 9 9 9.8 10.2 10.2C10.6 7.4 11.2 4.8 13 2.4Z",
  police: "M4.6 4.4H19.4V13A7.4 7.4 0 0 1 4.6 13Z",
};
const sign = (path: string, wet: boolean) => draw((pen) => { const p = new Path2D(path); pen.lineJoin = "round"; pen.fillStyle = DARK; pen.globalAlpha = 0.8; pen.fill(p); pen.globalAlpha = 1; pen.lineWidth = 3.4; pen.strokeStyle = DARK; pen.stroke(p); pen.lineWidth = 1.2; pen.strokeStyle = wet ? "#ff3244" : "#8f8f98"; pen.stroke(p); });

export function addIcons(map: Chart) {
  const add = (name: string, image: ImageData) => { if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: DENSE }); };
  for (const way of ["up", "down", "still"] as const) { add(`${way}0`, line(WAYS[way], "#7f8b91", 1.1)); add(`${way}1`, line(WAYS[way], "#c3d3da", 1.3)); add(`${way}2`, line(WAYS[way], "#ffffff", 1.6)); }
  add("mute", line("M8.6 8.6L15.4 15.4M15.4 8.6L8.6 15.4", "#56565e", 1.1));
  for (const [name, path] of Object.entries(SIGNS)) { add(`${name}0`, sign(path, false)); add(`${name}1`, sign(path, true)); }
}
