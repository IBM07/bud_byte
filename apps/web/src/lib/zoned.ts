/**
 * Calendar days and clock times in the user's own zone. The server renders in UTC and the browser
 * may be elsewhere, so nothing here reads the machine's zone. Days are "YYYY-MM-DD", times "HH:MM".
 */

/** The calendar day a moment falls on. */
export function dayOf(ms: number, timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date(ms));
}

/** The 24-hour clock time of a moment. */
export function clockOf(ms: number, timeZone: string): string {
  return new Intl.DateTimeFormat("en-GB", { timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(ms));
}

export function addDays(day: string, days: number): string {
  return new Date(Date.parse(`${day}T00:00:00Z`) + days * 86_400_000).toISOString().slice(0, 10);
}

/** 0 = Monday, like the API. */
export function weekdayOf(day: string): number {
  return (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
}

/** The moment a wall clock in `timeZone` shows `clock` on `day`. */
export function momentOf(day: string, clock: string, timeZone: string): number {
  const wall = Date.parse(`${day}T${clock}:00Z`);
  const shownAt = (ms: number) => Date.parse(`${dayOf(ms, timeZone)}T${clockOf(ms, timeZone)}:00Z`);
  // Twice: the first guess can land on the other side of a clock change.
  let ms = wall;
  for (let i = 0; i < 2; i += 1) ms += wall - shownAt(ms);
  return ms;
}
