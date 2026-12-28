/** The panel speaks two languages. Every sentence is written once, with the two side by side: t("Rio agora", "River now"). */
export type Lang = "pt" | "en";
export const LANGS: Lang[] = ["pt", "en"];
export const isLang = (text: string | undefined): text is Lang => text === "pt" || text === "en";
/** What the choice of the reader is kept under. */
export const COOKIE = "lang";

/** The hours on screen are always the ones of the state, wherever the reader is. */
const TZ = "America/Sao_Paulo";
const NTH = new Intl.PluralRules("en", { type: "ordinal" }), ENDS: Record<string, string> = { one: "st", two: "nd", few: "rd", other: "th" };

function make(lang: Lang) {
  const pt = lang === "pt", local = pt ? "pt-BR" : "en-GB", t = <T,>(inPt: T, inEn: T): T => (pt ? inPt : inEn);
  const number = (digits: number) => new Intl.NumberFormat(local, { minimumFractionDigits: digits, maximumFractionDigits: digits }), one = number(1), two = number(2), whole = number(0);
  const time = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(local, { timeZone: TZ, ...o });
  const clock = time({ hour: "2-digit", minute: "2-digit" }), week = time({ weekday: "short" }), weekPt = time({ weekday: "short", day: "2-digit" }), dayPt = time({ day: "2-digit", month: "2-digit" }), longPt = time({ day: "numeric", month: "long", year: "numeric" }), monthPt = time({ month: "long", year: "numeric" }), shortPt = time({ month: "short", year: "numeric" });
  // The English dates are put together here: how the parts are joined changes from one browser to another.
  const d = time({ day: "numeric" }), m = time({ month: "long" }), y = time({ year: "numeric" }), dayMonth = (at: number) => `${d.format(at)} ${m.format(at)}`;

  const count = (n: number) => whole.format(n), decimal = (n: number) => one.format(n);
  const hourOf = (at: number) => clock.format(at);
  /** "26 de dezembro" */
  const dateIn = (at: number) => t(longPt.format(at).replace(/ de \d+$/, ""), dayMonth(at));
  const metres = (cm: number, fine = true) => `${(fine ? two : one).format(cm / 100)} m`;
  const steady = t("parado", "steady");
  return {
    lang, t, count, decimal, metres, hourOf, dateIn,
    /** How far a level is from the usual one: +2,30 m. */
    signed: (cm: number) => `${cm < 0 ? "−" : "+"}${two.format(Math.abs(cm) / 100)} m`,
    /** "26/12", and in English "26 Dec", which nobody reads the other way round. */
    dayOf: (at: number) => t(dayPt.format(at), `${d.format(at)} ${m.format(at).slice(0, 3)}`),
    dayName: (at: number) => week.format(at).replace(".", ""),
    weekday: (at: number) => t(weekPt.format(at).replace(".", ""), `${week.format(at)} ${d.format(at)}`),
    dateOf: (at: number) => t(longPt.format(at), `${dayMonth(at)} ${y.format(at)}`),
    /** "30 de abril, 19:00" */
    momentOf: (at: number) => `${dateIn(at)}, ${hourOf(at)}`,
    /** The same inside a sentence: "30 de abril às 19:00". */
    momentIn: (at: number) => `${dateIn(at)} ${t("às", "at")} ${hourOf(at)}`,
    /** "maio de 2024" */
    monthOf: (at: number) => t(monthPt.format(at), `${m.format(at)} ${y.format(at)}`),
    /** "mai 2024" */
    monthShort: (at: number) => t(shortPt.format(at).replace(".", "").replace(" de ", " "), `${m.format(at).slice(0, 3)} ${y.format(at)}`),
    speedOf: (cm: number) => (Math.abs(cm) < 1.5 ? steady : `${cm > 0 ? t("subindo", "rising") : t("baixando", "falling")} ${Math.abs(cm) >= 100 ? `${one.format(Math.abs(cm) / 100)} m` : `${count(Math.abs(cm))} cm`} ${t("por hora", "per hour")}`),
    /** The same for a table: +12 cm/h. */
    rate: (cm: number) => (Math.abs(cm) < 1.5 ? steady : `${cm > 0 ? "+" : "−"}${count(Math.abs(cm))} cm/h`),
    steady,
    span: (hours: number) => (hours < 1 ? t("menos de 1 hora", "less than 1 hour") : `${count(hours)} ${Math.round(hours) === 1 ? t("hora", "hour") : t("horas", "hours")}`),
    ago: (ms: number) => { const min = Math.max(0, Math.round(ms / 60_000)), n = min < 60 ? `${min} min` : min < 2880 ? `${Math.round(min / 60)} h` : `${Math.round(min / 1440)} ${t("dias", "days")}`; return t(`há ${n}`, `${n} ago`); },
    /** An estimate is told by its highest number. */
    upTo: (what: string) => `${t("até", "up to")} ${what}`,
    places: (n: number) => `${count(n)} ${n === 1 ? t("lugar", "place") : t("lugares", "places")}`,
    towns: (n: number) => `${count(n)} ${n === 1 ? t("cidade", "town") : t("cidades", "towns")}`,
    floods: (n: number) => `${count(n)} ${n === 1 ? t("enchente", "flood") : t("enchentes", "floods")}`,
    /** The place of a flood among the others: "2ª", "2nd". */
    nth: (n: number) => t(`${n}ª`, `${n}${ENDS[NTH.select(n)]}`),
    /** Names on their own are the same in both, but not the word for a river. */
    riverOf: (name: string) => t(name, name === "Rio Uruguai" ? "Uruguay River" : name.split(" / ")[0].replace(/^Lago /, "Lake ").replace(/^(Rio|Arroio|Lagoa|Canal) (?:d[aeo]s? )?(.+)$/, (_, kind: string, own: string) => `${own} ${{ Rio: "River", Arroio: "Creek", Lagoa: "Lagoon", Canal: "Channel" }[kind]}`)),
  };
}
/** Everything that is said in a language: sentences, numbers, dates and hours. */
export type Say = ReturnType<typeof make>;
const BOTH: Record<Lang, Say> = { pt: make("pt"), en: make("en") };
export const speak = (lang: Lang): Say => BOTH[lang];
/** A table of names, made once for each language. */
export function each<T>(of: (s: Say) => T): (s: Say) => T { const kept: Partial<Record<Lang, T>> = {}; return (s) => (kept[s.lang] ??= of(s)); }

/** The language of whoever comes for the first time, from what the browser says it reads: Portuguese if it comes before English, English for everybody else.
 * What says nothing at all is not a browser but a robot that makes the preview of a link, and the panel is about a state of Brazil. */
export function heard(accepts: string | null): Lang {
  if (!accepts?.trim()) return "pt";
  const wants = accepts.split(",").map((part) => { const [tag, ...rest] = part.trim().toLowerCase().split(";"), q = rest.map((r) => r.trim()).find((r) => r.startsWith("q=")); return { lang: tag.split("-")[0], q: q ? Number(q.slice(2)) || 0 : 1 }; });
  const best = (lang: string) => Math.max(0, ...wants.filter((w) => w.lang === lang).map((w) => w.q)), first = wants.findIndex((w) => w.lang === "pt"), other = wants.findIndex((w) => w.lang === "en");
  return best("pt") > best("en") || (best("pt") > 0 && best("pt") === best("en") && first < other) ? "pt" : "en";
}
