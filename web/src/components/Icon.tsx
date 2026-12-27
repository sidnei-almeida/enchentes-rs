/** The few symbols of the panel, thin lines on one grid, kin to the target of the brand. */
const DRAWN = {
  play: "M8 5.5L18.5 12L8 18.5Z", pause: "M9 6V18M15 6V18", back: "M14.5 5.5L8 12L14.5 18.5", up: "M12 19V5.5M6.5 11L12 5.5L17.5 11",
  rising: "M6 15L12 9L18 15", falling: "M6 9L12 15L18 9", more: "M12 5.5V18.5M5.5 12H18.5", less: "M5.5 12H18.5", whole: "M5 9.5V5H9.5M14.5 5H19V9.5M19 14.5V19H14.5M9.5 19H5V14.5",
  search: "M10.5 4.5A6 6 0 1 1 10.5 16.5A6 6 0 1 1 10.5 4.5ZM15 15L20 20", close: "M7 7L17 17M17 7L7 17", open: "M9.5 6.5L15 12L9.5 17.5",
  now: "M12 6A6 6 0 0 1 12 18A6 6 0 0 1 12 6ZM12 2.5V8.5M12 15.5V21.5M2.5 12H8.5M15.5 12H21.5", rise: "M3 15.5C5.2 13.4 6.8 13.4 9 15.5S12.8 17.6 15 15.5S18.8 13.4 21 15.5M3 20C5.2 17.9 6.8 17.9 9 20S12.8 22.1 15 20S18.8 17.9 21 20M12 11V3M8.5 6.5L12 3L15.5 6.5",
  past: "M5.2 7.2A8.2 8.2 0 1 1 3.9 13M5 3V7.5H9.5M12 7.8V12.4L15.2 14.4", score: "M20 11A8.2 8.2 0 1 1 15.4 4.6M8.4 11.6L11.6 14.8L20.4 5.6",
};
export type IconName = keyof typeof DRAWN;
export const Icon = ({ name }: { name: IconName }) => <svg className={`icon i-${name}`} viewBox="0 0 24 24" aria-hidden><path d={DRAWN[name]} /></svg>;
