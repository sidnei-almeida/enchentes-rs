const TZ = "America/Sao_Paulo";
const one = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }), two = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }), whole = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 });
const clock = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" }), day = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, day: "2-digit", month: "2-digit" });
const week = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, weekday: "short", day: "2-digit" }), long = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, day: "numeric", month: "long", year: "numeric" });

export const metres = (cm: number, fine = true) => `${(fine ? two : one).format(cm / 100)} m`;
/** How far a level is from the usual one: +2,30 m. */
export const signed = (cm: number) => `${cm < 0 ? "−" : "+"}${two.format(Math.abs(cm) / 100)} m`;
export const against = (cm: number) => `${two.format(Math.abs(cm) / 100)} m ${cm < 0 ? "abaixo" : "acima"} do nível comum`;
export const count = (n: number) => whole.format(n);
export const decimal = (n: number) => one.format(n);
export const hourOf = (at: number) => clock.format(at);
export const dayOf = (at: number) => day.format(at);
const name = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ, weekday: "short" });
export const dayName = (at: number) => name.format(at).replace(".", "");
export const weekday = (at: number) => week.format(at).replace(".", "");
export const dateOf = (at: number) => long.format(at);
/** "26 de dezembro" */
export const dateIn = (at: number) => long.format(at).replace(/ de \d+$/, "");
/** "30 de abril, 19:00" */
export const momentOf = (at: number) => `${long.format(at).replace(/ de \d+$/, "")}, ${clock.format(at)}`;
export const speedOf = (cm: number) => (Math.abs(cm) < 1.5 ? "parado" : `${cm > 0 ? "subindo" : "baixando"} ${Math.abs(cm) >= 100 ? `${one.format(Math.abs(cm) / 100)} m` : `${whole.format(Math.abs(cm))} cm`} por hora`);
/** The same for a table: +12 cm/h. */
export const rate = (cm: number) => (Math.abs(cm) < 1.5 ? "parado" : `${cm > 0 ? "+" : "−"}${whole.format(Math.abs(cm))} cm/h`);
export const span = (hours: number) => (hours < 1 ? "menos de 1 hora" : `${whole.format(hours)} ${Math.round(hours) === 1 ? "hora" : "horas"}`);
export const ago = (ms: number) => { const min = Math.max(0, Math.round(ms / 60_000)); return min < 60 ? `há ${min} min` : min < 2880 ? `há ${Math.round(min / 60)} h` : `há ${Math.round(min / 1440)} dias`; };
