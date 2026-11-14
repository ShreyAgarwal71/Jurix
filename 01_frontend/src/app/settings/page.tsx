"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/lib/api";
import {
  getSettings,
  updateSettings,
  type Jurisdiction,
  type Settings,
  type SettingsUpdate,
  type Theme,
} from "@/lib/settings";
import { DeleteAccount } from "./delete-account";
import { THEME_CHANGED } from "../components/theme-sync";

// The settings page (US-04-A, T-76): display name, sign-in email, default jurisdiction and
// display theme, saved through PATCH /users/me.

export default function SettingsPage() {
  const { getToken } = useAuth();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [name, setName] = useState("");
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction | "">("");
  const [theme, setTheme] = useState<Theme>("system");
  const [nameError, setNameError] = useState("");
  const [error, setError] = useState("");
  const [needsTerms, setNeedsTerms] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [tourError, setTourError] = useState("");
  const router = useRouter();

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded = await getSettings(await getToken());
        if (active) show(loaded);
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.code === "terms_acceptance_required")
          setNeedsTerms(true);
        else
          setError(
            e instanceof Error ? e.message : "Unable to load your settings.",
          );
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken]);

  // Fills the form with the settings as stored.
  function show(loaded: Settings) {
    setSettings(loaded);
    setName(loaded.display_name ?? "");
    setJurisdiction(loaded.default_jurisdiction ?? "");
    setTheme(loaded.theme);
  }

  // Any change hides "Saved" until the next save.
  function edited<T>(set: (value: T) => void) {
    return (value: T) => {
      set(value);
      setSaved(false);
    };
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!settings || saving) return;
    if (settings.display_name && !name.trim()) {
      setNameError("Display name is required");
      return;
    }
    setNameError("");
    setError("");
    setSaving(true);
    const changes: SettingsUpdate = {
      default_jurisdiction: jurisdiction || null,
      theme,
    };
    if (name.trim()) changes.display_name = name;
    try {
      const stored = await updateSettings(await getToken(), changes);
      show(stored);
      window.dispatchEvent(
        new CustomEvent(THEME_CHANGED, { detail: stored.theme }),
      );
      setSaved(true);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Unable to save your settings.",
      );
    } finally {
      setSaving(false);
    }
  }

  // Marks the walkthrough as not seen and opens the home page, where it runs over the page's buttons.
  async function showTour() {
    if (restarting) return;
    setRestarting(true);
    setTourError("");
    try {
      await updateSettings(await getToken(), { walkthrough_seen: false });
      router.push("/");
    } catch (e) {
      setTourError(
        e instanceof Error ? e.message : "Unable to restart the tour.",
      );
      setRestarting(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-2xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Settings</h1>
      {error && (
        <p role="alert" className="text-red-700 dark:text-red-300">
          {error}
        </p>
      )}
      {needsTerms && (
        <p>
          Accept the{" "}
          <Link className="underline" href="/terms">
            current research terms
          </Link>{" "}
          to see your settings.
        </p>
      )}
      {!settings && !error && !needsTerms && (
        <p role="status">Loading your settings…</p>
      )}
      {settings && (
        <form onSubmit={submit} className="space-y-5">
          <div>
            <label htmlFor="display-name" className="block font-semibold">
              Display name
            </label>
            <input
              id="display-name"
              value={name}
              onChange={(e) => edited(setName)(e.target.value)}
              maxLength={80}
              aria-invalid={nameError ? true : undefined}
              aria-describedby={nameError ? "display-name-error" : undefined}
              className="mt-2 w-full rounded-lg border p-3"
            />
            {nameError && (
              <p
                id="display-name-error"
                className="text-sm text-red-700 dark:text-red-300"
              >
                {nameError}
              </p>
            )}
          </div>
          <div>
            <p className="font-semibold">Email</p>
            <p className="mt-2">{settings.email}</p>
            <p className="text-sm">
              Your sign-in email can&apos;t be changed here.
            </p>
          </div>
          <div>
            <label
              htmlFor="default-jurisdiction"
              className="block font-semibold"
            >
              Default jurisdiction
            </label>
            <select
              id="default-jurisdiction"
              value={jurisdiction}
              onChange={(e) =>
                edited(setJurisdiction)(e.target.value as Jurisdiction | "")
              }
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="">No default</option>
              <option value="US-IN">Indiana + federal law</option>
              <option value="US-FED">Federal law only</option>
            </select>
          </div>
          <div>
            <label htmlFor="theme" className="block font-semibold">
              Display theme
            </label>
            <select
              id="theme"
              value={theme}
              onChange={(e) => edited(setTheme)(e.target.value as Theme)}
              className="mt-2 w-full rounded-lg border p-3 bg-background"
            >
              <option value="light">Light</option>
              <option value="dark">Dark</option>
              <option value="system">System</option>
            </select>
          </div>
          <button
            disabled={saving}
            className="rounded-lg bg-blue-700 px-5 py-3 text-white disabled:opacity-50"
          >
            {saving ? "Saving…" : "Save"}
          </button>
          {saved && <p role="status">Saved</p>}
        </form>
      )}
      {settings && (
        <section aria-labelledby="walkthrough-heading" className="space-y-2">
          <h2 id="walkthrough-heading" className="text-xl font-semibold">
            Walkthrough
          </h2>
          <p>Go back to the home page and see what each of its buttons does.</p>
          <button
            type="button"
            disabled={restarting}
            className="rounded-lg border px-5 py-3 font-semibold disabled:opacity-50"
            onClick={showTour}
          >
            Show the tour again
          </button>
          {tourError && (
            <p role="alert" className="text-red-700 dark:text-red-300">
              {tourError}
            </p>
          )}
        </section>
      )}
      <DeleteAccount />
    </main>
  );
}
