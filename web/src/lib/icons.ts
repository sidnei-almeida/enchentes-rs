import type { Map as Chart } from "maplibre-gl";

type Pen = CanvasRenderingContext2D;
const SIZE = 24, DENSE = 3, DARK = "#000";

function draw(paint: (pen: Pen) => void): ImageData {
  const canvas = document.createElement("canvas"); canvas.width = canvas.height = SIZE * DENSE;
  const pen = canvas.getContext("2d")!; pen.scale(DENSE, DENSE); paint(pen);
  return pen.getImageData(0, 0, canvas.width, canvas.height);
}
/** Lights on a grid, with the dark around them that keeps them apart from what is below. */
const lights = (rows: string[], color: string, size: number) => draw((pen) => {
  const left = (SIZE - rows[0].length * size) / 2, top = (SIZE - rows.length * size) / 2, on = rows.flatMap((row, y) => [...row].flatMap((c, x) => (c === "1" ? [[left + x * size, top + y * size]] : [])));
  pen.fillStyle = DARK; for (const [x, y] of on) pen.fillRect(x - 1.8, y - 1.8, size + 3.6, size + 3.6);
  pen.fillStyle = color; for (const [x, y] of on) pen.fillRect(x, y, size, size);
});
/** A gauge: where the river is going, brighter the rarer its level is. */
const WAYS = { up: ["0001000", "0010100", "0100010", "1000001"], down: ["1000001", "0100010", "0010100", "0001000"], still: ["11111"] };
/** What serves the town. */
const SIGNS: Record<string, string[]> = {
  school: ["000010000", "001111100", "111111111", "001111101", "001111101", "001111101", "000111001"], health: ["001100", "001100", "111111", "111111", "001100", "001100"],
  fire: ["0001000", "0001100", "0101100", "1101110", "1111111", "1111111", "0111110"], police: ["1111111", "1111111", "1111111", "0111110", "0111110", "0011100", "0001000"],
};

export function addIcons(map: Chart) {
  const add = (name: string, image: ImageData) => { if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: DENSE }); };
  for (const way of ["up", "down", "still"] as const) { add(`${way}0`, lights(WAYS[way], "#7f8b91", 2)); add(`${way}1`, lights(WAYS[way], "#c3d3da", 2)); add(`${way}2`, lights(WAYS[way], "#ffffff", 2.4)); }
  add("mute", lights(["101", "010", "101"], "#5a5a5a", 2));
  for (const [name, path] of Object.entries(SIGNS)) { add(`${name}0`, lights(path, "#8f8f8f", 2)); add(`${name}1`, lights(path, "#ff5b57", 2)); }
}
