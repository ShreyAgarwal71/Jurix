import type { Theme } from "./settings";

// The display theme on every page (US-04-A, T-77).

export const THEME_STORAGE_KEY = "jurix-theme";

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
