"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useState } from "react";
import { getSettings, type Theme } from "@/lib/settings";
import { applyTheme, THEME_STORAGE_KEY } from "@/lib/theme";

// Keeps every page in the signed-in user's saved theme (US-04-A, T-77). Signed out, the page keeps
// the theme this browser saved last, so the sign-in page and the first page after signing in use
// it; a browser with nothing saved starts in light, and signing out switches back to light.

export const THEME_CHANGED = "jurix-theme-changed";

export function ThemeSync() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [theme, setTheme] = useState<Theme>(storedTheme);
  const [wasSignedIn, setWasSignedIn] = useState(false);

  if (isLoaded && isSignedIn && !wasSignedIn) setWasSignedIn(true);
  if (isLoaded && !isSignedIn && wasSignedIn) {
    setWasSignedIn(false);
    setTheme("light");
  }

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const settings = await getSettings(await getToken());
        if (active) setTheme(settings.theme);
      } catch {}
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  useEffect(() => {
    const changed = (e: Event) => setTheme((e as CustomEvent<Theme>).detail);
    window.addEventListener(THEME_CHANGED, changed);
    return () => window.removeEventListener(THEME_CHANGED, changed);
  }, []);

  useEffect(() => {
    applyTheme(theme);
    if (theme !== "system") return;
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const follow = () => applyTheme("system");
    media.addEventListener("change", follow);
    return () => media.removeEventListener("change", follow);
  }, [theme]);

  return null;
}

// The theme saved in the browser on the last visit, so the page starts in it.
function storedTheme(): Theme {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark" || saved === "system") return saved;
  } catch {}
  return "light";
}
