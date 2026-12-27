/** A phone, a tablet or a small machine: the map is drawn with fewer points and what moves is shorter. */
export const isLight = () => matchMedia("(pointer: coarse)").matches || (navigator.hardwareConcurrency ?? 8) <= 4;
