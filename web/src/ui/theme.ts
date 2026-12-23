// Colour theme: data-theme on <html>, light by default, remembered in localStorage.
// Storage can be blocked (private mode, policy), so every access sits in try/catch and falls back to light.
export type Theme = "light" | "dark";

export const THEME_KEY = "saakshya.theme";

export function readTheme(): Theme {
  try {
    return window.localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

export function showTheme(theme: Theme): void {
  document.documentElement.setAttribute("data-theme", theme);
}

export function saveTheme(theme: Theme): void {
  showTheme(theme);
  try {
    window.localStorage.setItem(THEME_KEY, theme);
  } catch {
    // Not saved; the screen still changes for this visit.
  }
}
