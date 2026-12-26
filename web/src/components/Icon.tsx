const PATHS = {
  now: "M3 7.2 9 4.5l6 2.7 6-2.7v12.3l-6 2.7-6-2.7-6 2.7ZM9 4.5v12.3M15 7.2v12.3",
  rise: "M3 19c2.2 0 2.2-1.6 4.5-1.6S9.7 19 12 19s2.2-1.6 4.5-1.6S18.8 19 21 19M3 14.6c2.2 0 2.2-1.6 4.5-1.6s2.2 1.6 4.5 1.6 2.2-1.6 4.5-1.6 2.3 1.6 4.5 1.6M12 10V3M8.8 6 12 2.8 15.2 6",
  past: "M4 12a8 8 0 1 0 2.6-5.9M4 4.5v4h4M12 8v4.4l3 1.8",
  score: "M4.5 12.5 9.5 17.5 19.5 6.5",
  play: "M8 5.5v13l10.5-6.5Z", pause: "M8.5 5.5v13M15.5 5.5v13", back: "M14.5 5.5 8 12l6.5 6.5",
  home: "M4 11.5 12 5l8 6.5M6.5 10v9h11v-9", school: "M3.5 9.5 12 5.5l8.5 4-8.5 4ZM7 11.5v4.7c2 1.9 8 1.9 10 0v-4.7", health: "M12 5.5v13M5.5 12h13", street: "M8 4.5 5.5 19.5M16 4.5l2.5 15M12 5v2.5M12 11v2.5M12 17v2.5",
};
export type IconName = keyof typeof PATHS;
export const Icon = ({ name }: { name: IconName }) => <svg className={`icon i-${name}`} viewBox="0 0 24 24" aria-hidden><path d={PATHS[name]} /></svg>;
