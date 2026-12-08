import type { Theme } from "./settings";

// The display theme on every page (US-04-A, T-77).

export const THEME_STORAGE_KEY = "jurix-display-theme";

// Runs in <head> before the first paint (US-03-B-01, T-104), so no page shows the other theme
// first.
export const THEME_SCRIPT = `try{var t=localStorage.getItem("${THEME_STORAGE_KEY}");var d=t==="dark"||(t==="system"&&matchMedia("(prefers-color-scheme: dark)").matches);document.documentElement.dataset.theme=d?"dark":"light"}catch(e){}`;

// Sets data-theme on <html> to light or dark; "system" follows the device setting.
export function applyTheme(theme: Theme) {
  const dark =
    theme === "dark" ||
    (theme === "system" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {}
}
