// Display preferences, kept in this browser: theme, the period the dashboard opens
// with, and the time zone clock times are shown in (the signed-in account's, else the
// browser's).

import type { PeriodKey } from "./types";

export type Theme = "system" | "light" | "dark";
export type StartPeriod = PeriodKey | "last";

const KEYS = { theme: "qmind-theme", startPeriod: "qmind-start-period", timezone: "qmind-timezone" };

function read(key: string): string | null {
  try { return localStorage.getItem(key); } catch { return null; }
}

function write(key: string, value: string | null) {
  try {
    if (value == null) localStorage.removeItem(key);
    else localStorage.setItem(key, value);
  } catch { /* storage unavailable: lasts for this page only */ }
}

export const browserTimezone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

export const prefs = {
  theme: (): Theme => (read(KEYS.theme) as Theme | null) ?? "system",
  setTheme: (theme: Theme) => { write(KEYS.theme, theme); applyTheme(); },
  startPeriod: (): StartPeriod => (read(KEYS.startPeriod) as StartPeriod | null) ?? "last",
  setStartPeriod: (period: StartPeriod) => write(KEYS.startPeriod, period),
  timezone: (): string => read(KEYS.timezone) ?? browserTimezone(),
  setTimezone: (tz: string | null) => write(KEYS.timezone, tz),
};

/** "system" follows the operating system (the stylesheet's media query); the others override it. */
export function applyTheme() {
  const theme = prefs.theme();
  if (theme === "system") document.documentElement.removeAttribute("data-theme");
  else document.documentElement.setAttribute("data-theme", theme);
}

/** A time of day (or date and time) in the preferred time zone, with the zone's short name. */
export function clock(iso: string | Date, withDate = false): string {
  const when = typeof iso === "string" ? new Date(iso) : iso;
  if (Number.isNaN(when.getTime())) return String(iso);
  return when.toLocaleString(undefined, {
    timeZone: prefs.timezone(), timeZoneName: "short", hour: "2-digit", minute: "2-digit", second: "2-digit",
    ...(withDate ? { year: "numeric", month: "short", day: "numeric" } : {}),
  });
}
