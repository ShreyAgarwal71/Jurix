"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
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
import { ErrorNotice } from "../components/error-notice";
import { Loading, PageHead } from "../components/ui";

// The settings page (US-04-A, T-76): display name, sign-in email, default jurisdiction and
// display theme, saved through PATCH /users/me.

export default function SettingsPage() {
  const { getToken } = useAuth();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [name, setName] = useState("");
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction | "">("");
  const [theme, setTheme] = useState<Theme>("system");
  const [nameError, setNameError] = useState("");
  const [needsTerms, setNeedsTerms] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [restarting, setRestarting] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [tourError, setTourError] = useState<Error | null>(null);
  const router = useRouter();
  const formRef = useRef<HTMLFormElement>(null);
  const [loadRetry, setLoadRetry] = useState(0);

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const loaded = await getSettings(await getToken());
        if (active) show(loaded);
      } catch (e) {
        if (!active) return;
        if (e instanceof ApiError && e.code === "terms_acceptance_required") {
          setNeedsTerms(true);
        }
        setError(
          e instanceof Error
            ? e
            : new Error("Your settings could not be loaded. Reload the page."),
        );
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, loadRetry]);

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
      setNameError("Display name is required.");
      return;
    }
    if (Array.from(name.trim()).length > 80) {
      setNameError("Display name must be at most 80 characters.");
      return;
    }
    setNameError("");
    setSaved(false);
    setError(null);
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
        e instanceof Error
          ? e
          : new Error("Your settings could not be saved. Check the form."),
      );
    } finally {
      setSaving(false);
    }
  }

  // Marks the walkthrough as not seen and opens the home page, where it runs over the page's buttons.
  async function showTour() {
    if (restarting) return;
    setRestarting(true);
    setTourError(null);
    try {
      await updateSettings(await getToken(), { walkthrough_seen: false });
      router.push("/");
    } catch (e) {
      setTourError(
        e instanceof Error
          ? e
          : new Error(
              "The tour could not be restarted. Return to the home page.",
            ),
      );
      setRestarting(false);
    }
  }

  function retrySettings() {
    if (settings) {
      formRef.current?.requestSubmit();
    } else {
      setError(null);
      setNeedsTerms(false);
      setLoadRetry((previous) => previous + 1);
    }
  }

  return (
    <>
      <PageHead title="Settings" description="Your profile, defaults and account." />
      <div className="jx-stack">
        <ErrorNotice error={error} onRetry={retrySettings} retrying={saving} />
        {needsTerms && (
          <p>
            Accept the{" "}
            <Link className="jx-link" href="/terms">
              current research terms
            </Link>{" "}
            to see your settings.
          </p>
        )}
        {!settings && !error && !needsTerms && (
          <Loading label="Loading your settings…" />
        )}
        <div className="jx-bento">
          {settings && (
            <form ref={formRef} onSubmit={submit}>
              <section aria-labelledby="profile-heading" className="jx-card jx-bento-profile">
                <h2 id="profile-heading">Profile</h2>
                <div className="jx-grid jx-grid-2">
                  <div className="jx-field">
                    <label htmlFor="display-name" className="jx-label">
                      Display name
                    </label>
                    <input
                      id="display-name"
                      value={name}
                      onChange={(e) => edited(setName)(e.target.value)}
                      maxLength={80}
                      aria-invalid={nameError ? true : undefined}
                      aria-describedby={nameError ? "display-name-error" : undefined}
                      className="jx-input"
                    />
                    {nameError && (
                      <p
                        id="display-name-error"
                        className="jx-error-text"
                      >
                        {nameError}
                      </p>
                    )}
                  </div>
                  <div className="jx-field">
                    <p className="jx-label">Email</p>
                    <p className="jx-bento-value wrap-break-word">{settings.email}</p>
                    <p className="jx-hint">
                      Your sign-in email can&apos;t be changed here.
                    </p>
                  </div>
                </div>
              </section>
              <section aria-labelledby="preferences-heading" className="jx-card jx-bento-preferences">
                <h2 id="preferences-heading">Preferences</h2>
                <div className="jx-field">
                  <label
                    htmlFor="default-jurisdiction"
                    className="jx-label"
                  >
                    Default jurisdiction
                  </label>
                  <select
                    id="default-jurisdiction"
                    value={jurisdiction}
                    onChange={(e) =>
                      edited(setJurisdiction)(e.target.value as Jurisdiction | "")
                    }
                    className="jx-select"
                  >
                    <option value="">No default</option>
                    <option value="US-IN">Indiana + federal law</option>
                    <option value="US-FED">Federal law only</option>
                  </select>
                </div>
                <div className="jx-field">
                  <label htmlFor="theme" className="jx-label">
                    Display theme
                  </label>
                  <select
                    id="theme"
                    value={theme}
                    onChange={(e) => edited(setTheme)(e.target.value as Theme)}
                    className="jx-select"
                  >
                    <option value="light">Light</option>
                    <option value="dark">Dark</option>
                    <option value="system">System</option>
                  </select>
                </div>
                <div className="jx-actions justify-end">
                  {saved && <p role="status" className="jx-badge jx-badge-success">Saved</p>}
                  <button
                    disabled={saving}
                    className="jx-btn jx-btn-primary"
                  >
                    {saving ? "Saving…" : "Save"}
                  </button>
                </div>
              </section>
            </form>
          )}
          {settings && (
            <section aria-labelledby="walkthrough-heading" className="jx-card jx-bento-tour">
              <h2 id="walkthrough-heading">
                Walkthrough
              </h2>
              <p className="jx-small jx-muted">See what each button on the home page does.</p>
              <button
                type="button"
                disabled={restarting}
                className="jx-btn"
                onClick={showTour}
              >
                Show the tour again
              </button>
              <ErrorNotice error={tourError} onRetry={showTour} retrying={restarting} />
            </section>
          )}
          <div className="jx-bento-danger">
            <DeleteAccount />
          </div>
        </div>
      </div>
    </>
  );
}
