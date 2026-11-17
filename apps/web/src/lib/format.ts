/**
 * Date/time formatting. Always pass the user's timezone so server and client render
 * the same string (no hydration mismatch, and times match the user's clock).
 */

export function formatTime(iso: string, timeZone: string) {
  return new Intl.DateTimeFormat("en-GB", { hour: "numeric", minute: "2-digit", hour12: true, timeZone })
    .format(new Date(iso))
    .replace(":00", "")
    .replace(" ", " ");
}

export function formatDay(iso: string, timeZone: string, now = Date.now()) {
  const day = (t: number) => new Intl.DateTimeFormat("en-CA", { timeZone }).format(new Date(t));
  const target = day(new Date(iso).getTime());
  if (target === day(now)) return "Today";
  if (target === day(now + 86_400_000)) return "Tomorrow";
  if (target === day(now - 86_400_000)) return "Yesterday";
  return new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "short", timeZone }).format(
    new Date(iso),
  );
}

const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ["day", 86_400_000],
  ["hour", 3_600_000],
  ["minute", 60_000],
];

/** "2 hours ago", "in 5 minutes", "just now". */
export function formatRelative(iso: string, now = Date.now()) {
  const diff = new Date(iso).getTime() - now;
  const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  for (const [unit, ms] of UNITS) {
    if (Math.abs(diff) >= ms) return rtf.format(Math.round(diff / ms), unit);
  }
  return "just now";
}

export function greeting(timeZone: string, now = Date.now()) {
  const hour = Number(new Intl.DateTimeFormat("en-GB", { hour: "numeric", hour12: false, timeZone }).format(now));
  if (hour < 5) return "Still up";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}
