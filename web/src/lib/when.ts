/** "21 Dec 2026, 2:19 pm" (guide page 7): the day, the month in words, a 12-hour clock. */
export function formatWhen(iso: string, timeZone?: string): string {
  return new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    timeZone,
  });
}
