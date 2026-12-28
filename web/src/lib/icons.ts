import type { Map as Chart } from "maplibre-gl";
import { each, type Say } from "./say";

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
export const SIGNS: Record<string, string> = {
  school: "M12 3.4L22.4 8.6L12 13.8L1.6 8.6ZM5.8 12.4L12 15.5L18.2 12.4V14.6A6.2 6.2 0 0 1 5.8 14.6Z",
  health: "M8.8 4H15.2V8.8H20V15.2H15.2V20H8.8V15.2H4V8.8H8.8Z",
  fire: "M13 2.4C13.4 6.8 19 8.8 19 14A7 7 0 0 1 5 14C5 11.2 6.3 9.2 7.6 7.4C8.2 9 9 9.8 10.2 10.2C10.6 7.4 11.2 4.8 13 2.4Z",
  police: "M4.6 4.4H19.4V13A7.4 7.4 0 0 1 4.6 13Z",
  public: "M12 3.6L21 8.8H3ZM6 12V17.4M12 12V17.4M18 12V17.4M3.4 20.4H20.6",
  care: "M12 3.8L21 11.4H18.6V20.2H5.4V11.4H3ZM12 17.4L8.9 14.3A1.9 1.9 0 0 1 12 12.4A1.9 1.9 0 0 1 15.1 14.3Z",
  water: "M12 3C15 7.2 18.4 10.6 18.4 14.4A6.4 6.4 0 0 1 5.6 14.4C5.6 10.6 9 7.2 12 3ZM8.8 14.6A3.2 3.2 0 0 0 12 17.8",
  power: "M13.6 2.8L5.6 13.4H11L10.2 21.2L18.4 10.4H12.8Z",
  market: "M3 8.8H21L18.8 19.6H5.2ZM8 8.8L10.6 4.2M16 8.8L13.4 4.2",
  fuel: "M4.6 20.4V4H13.4V20.4ZM7 7H11V10.4H7ZM13.4 11H16.6V16.6A1.7 1.7 0 0 0 20 16.6V8.2L17.2 5.6",
  pharmacy: "M12 3.6A8.4 8.4 0 1 0 12 20.4A8.4 8.4 0 1 0 12 3.6ZM12 8V16M8 12H16",
  firm: "M3 20.2V10.4L9 14V10.4L15 14V4.2H19.2L21 20.2Z",
};
const sign = (path: string, wet: boolean) => draw((pen) => { const p = new Path2D(path); pen.lineJoin = "round"; pen.fillStyle = DARK; pen.globalAlpha = 0.8; pen.fill(p); pen.globalAlpha = 1; pen.lineWidth = 3.4; pen.strokeStyle = DARK; pen.stroke(p); pen.lineWidth = 1.2; pen.strokeStyle = wet ? "#ff3244" : "#8f8f98"; pen.stroke(p); });

/** What each kind is called, and in which order they matter when there is no room for all. */
export const KINDS = ["health", "school", "care", "fire", "police", "water", "power", "public", "market", "pharmacy", "fuel", "firm"];
export const kindsOf = each(({ t }): Record<string, string> => ({ health: t("Saúde", "Health"), school: t("Escola", "School"), care: t("Abrigo ou lar de idosos", "Shelter or care home"), fire: t("Bombeiros", "Fire station"), police: t("Polícia", "Police"), water: t("Água e esgoto", "Water and sewage"), power: t("Energia", "Power"), public: t("Serviço público", "Public service"), market: t("Mercado", "Market"), pharmacy: t("Farmácia", "Pharmacy"), fuel: t("Posto de combustível", "Fuel station"), firm: t("Empresa", "Business") }));
/** What has no name of its own is on the map by what it is, and that has a word in each language. Names stay as they are written on the door. */
export const COMMON: Record<string, string> = {
  "Escola": "School", "Escola Municipal": "Municipal school", "Escola Estadual": "State school", "Escola de Educação Infantil": "Nursery school", "Escola Municipal de Educação Infantil": "Municipal nursery school", "Escola de Ensino Fundamental": "Primary school", "Creche": "Day nursery",
  "Posto de Saúde": "Health post", "Posto de saúde": "Health post", "Posto de Saúde Municipal": "Municipal health post", "Unidade Básica de Saúde": "Health post", "Centro de Especialidades Médicas": "Medical centre", "Pronto Socorro": "Emergency room", "Asilo": "Care home", "Casa de Repouso": "Care home", "Casa de Acolhimento": "Shelter",
  "Bombeiros": "Fire station", "Corpo de Bombeiros": "Fire station", "Polícia": "Police", "Posto Policial": "Police post", "Delegacia": "Police station", "Delegacia de Polícia": "Police station", "Polícia Civil": "Civil police", "Delegacia de Polícia Civil": "Civil police station", "Guarda Municipal": "Municipal guard", "Polícia Rodoviária Federal": "Federal highway police", "Polícia Rodoviária Estadual": "State highway police",
  "Subestação de energia": "Power substation", "Estação de água ou esgoto": "Water or sewage plant", "Estação de Tratamento de Esgoto": "Sewage treatment plant",
  "Correios": "Post office", "Correio": "Post office", "Agência dos Correios": "Post office", "Prefeitura Municipal": "Town hall", "Câmara de Vereadores": "Town council", "Câmara Municipal de Vereadores": "Town council", "Fórum": "Courthouse", "Justiça do Trabalho": "Labour court", "Justiça Federal": "Federal court", "Ministério Público": "Public prosecutor’s office", "Conselho Tutelar": "Child protection office", "Secretaria Municipal de Educação": "Municipal education office",
  "Supermercado": "Supermarket", "Farmácia": "Pharmacy", "Posto de combustível": "Fuel station", "Metalúrgica": "Metalworks", "Fabrica de Moveis": "Furniture factory", "Transportadora": "Haulage company",
};
export const calledIn = ({ t }: Say, name: string) => t(name, COMMON[name] ?? name);

export function addIcons(map: Chart) {
  const add = (name: string, image: ImageData) => { if (!map.hasImage(name)) map.addImage(name, image, { pixelRatio: DENSE }); };
  for (const way of ["up", "down", "still"] as const) { add(`${way}0`, line(WAYS[way], "#7f8b91", 1.1)); add(`${way}1`, line(WAYS[way], "#c3d3da", 1.3)); add(`${way}2`, line(WAYS[way], "#ffffff", 1.6)); }
  add("mute", line("M8.6 8.6L15.4 15.4M15.4 8.6L8.6 15.4", "#56565e", 1.1));
  for (const [name, path] of Object.entries(SIGNS)) { add(`${name}0`, sign(path, false)); add(`${name}1`, sign(path, true)); }
}
