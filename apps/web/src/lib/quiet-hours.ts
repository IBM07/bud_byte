const DAY = 24 * 60;
/** Longer than this is more likely a mix-up of am and pm than a wish. */
const LONG = 14 * 60;

const minutesOf = (clock: string) => {
  const [hours, minutes] = clock.split(":").map(Number);
  return hours * 60 + minutes;
};

const spoken = (clock: string) => {
  const [hours, minutes] = clock.split(":");
  const hour = Number(hours);
  return `${hour % 12 || 12}:${minutes} ${hour < 12 ? "am" : "pm"}`;
};

const count = (n: number, unit: string) => `${n} ${unit}${n === 1 ? "" : "s"}`;

/** "Quiet from 10:00 pm to 8:00 am (10 hours).", or null while a time is missing. Takes "HH:MM" values. */
export function describeQuietHours(start: string, end: string): { text: string; long: boolean } | null {
  if (!start || !end) return null;
  const length = (minutesOf(end) - minutesOf(start) + DAY) % DAY;
  if (length === 0) return { text: "No quiet hours: nudges can come at any time.", long: false };
  const hours = Math.floor(length / 60);
  const minutes = length % 60;
  const span = [hours && count(hours, "hour"), minutes && count(minutes, "minute")].filter(Boolean).join(" ");
  return { text: `Quiet from ${spoken(start)} to ${spoken(end)} (${span}).`, long: length > LONG };
}
