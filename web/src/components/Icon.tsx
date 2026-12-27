/** The few symbols that a button needs, thin lines on one grid. Everything else in the panel is said in words. */
const DRAWN = {
  play: "M8 5.5L18.5 12L8 18.5Z", pause: "M9 6V18M15 6V18", back: "M14.5 5.5L8 12L14.5 18.5", up: "M12 19V5.5M6.5 11L12 5.5L17.5 11",
  rising: "M6 15L12 9L18 15", falling: "M6 9L12 15L18 9", more: "M12 5.5V18.5M5.5 12H18.5", less: "M5.5 12H18.5", whole: "M5 9.5V5H9.5M14.5 5H19V9.5M19 14.5V19H14.5M9.5 19H5V14.5",
};
export type IconName = keyof typeof DRAWN;
export const Icon = ({ name }: { name: IconName }) => <svg className={`icon i-${name}`} viewBox="0 0 24 24" aria-hidden><path d={DRAWN[name]} /></svg>;
