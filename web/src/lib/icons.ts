import type { Map as Chart } from "maplibre-gl";

type Pen = CanvasRenderingContext2D;
const SIZE = 24, DENSE = 3;

function draw(paint: (pen: Pen) => void): ImageData {
  const canvas = document.createElement("canvas"); canvas.width = canvas.height = SIZE * DENSE;
  const pen = canvas.getContext("2d")!; pen.scale(DENSE, DENSE); pen.lineCap = pen.lineJoin = "round"; paint(pen);
  return pen.getImageData(0, 0, canvas.width, canvas.height);
}
/** A gauge: the arrow says where the river is going, the colour how rare its level is. */
const arrow = (way: "up" | "down" | "still" | "mute", color: string, full: boolean) => draw((pen) => {
  pen.strokeStyle = "#0c1114"; pen.lineWidth = 6.5; pen.fillStyle = color;
  const shape = new Path2D(way === "up" ? "M12 5.5L18.6 17.5L12 14.4L5.4 17.5Z" : way === "down" ? "M12 18.5L18.6 6.5L12 9.6L5.4 6.5Z" : way === "still" ? "M5.6 12H18.4" : "M7.4 7.4L16.6 16.6M16.6 7.4L7.4 16.6");
  pen.stroke(shape); pen.strokeStyle = color; pen.lineWidth = way === "still" ? 3.4 : way === "mute" ? 2.2 : 1.8; if (full && way !== "still" && way !== "mute") pen.fill(shape); pen.stroke(shape);
});
const SIGNS = {
  school: "M4 10L12 6L20 10L12 14ZM7.5 12V16.2C9 17.8 15 17.8 16.5 16.2V12",
  health: "M12 6.5V17.5M6.5 12H17.5",
  fire: "M12 5C13 8.5 16.6 10 16.6 13.8A4.6 4.6 0 0 1 7.4 13.8C7.4 11.8 8.6 11 9.4 9.2C10.4 10 10.8 10.6 11 11.4C11.8 9.6 12.4 7.6 12 5Z",
  police: "M12 5L18 7.4V12C18 15.6 15.4 18 12 19.2C8.6 18 6 15.6 6 12V7.4Z",
};
const sign = (path: string, wet: boolean) => draw((pen) => {
  pen.beginPath(); pen.roundRect(1.5, 1.5, 21, 21, 6); pen.fillStyle = wet ? "#ff6b5e" : "#1d282e"; pen.fill(); pen.lineWidth = 1.2; pen.strokeStyle = wet ? "#ffd3ce" : "#52636c"; pen.stroke();
  pen.lineWidth = 1.9; pen.strokeStyle = wet ? "#1a0504" : "#b9c6cc"; pen.stroke(new Path2D(path));
});

export function addIcons(map: Chart) {
  const add = (name: string, image: ImageData) => { if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: DENSE }); };
  for (const way of ["up", "down", "still"] as const) { add(`${way}0`, arrow(way, "#6f98a8", false)); add(`${way}1`, arrow(way, "#a5d0e0", true)); add(`${way}2`, arrow(way, "#ffffff", true)); }
  add("mute", arrow("mute", "#8b7fa6", false));
  for (const [name, path] of Object.entries(SIGNS)) { add(`${name}0`, sign(path, false)); add(`${name}1`, sign(path, true)); }
}
