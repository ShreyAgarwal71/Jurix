"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { getSettings, updateSettings } from "@/lib/settings";
import { AccountDeletedNotice } from "./components/account-deleted-notice";
import { AdminLinks } from "./components/admin-links";
import { DisclaimerBanner } from "./components/disclaimer-banner";
import { Walkthrough } from "./components/walkthrough";

export default function Home() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [displayName, setDisplayName] = useState<string | null>(null);
  const [touring, setTouring] = useState(false);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const settings = await getSettings(await getToken());
        if (!active) return;
        setDisplayName(settings.display_name);
        setTouring(settings.walkthrough_seen === false);
      } catch {
        if (active) setDisplayName(null);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  // Closes the walkthrough and saves that it was seen, so it is not shown on later visits.
  async function closeTour() {
    setTouring(false);
    try {
      await updateSettings(await getToken(), { walkthrough_seen: true });
    } catch {}
  }

  return (
    <main className="mx-auto w-full max-w-4xl space-y-8 px-6 py-10">
      <AccountDeletedNotice />
      <section className="space-y-4">
        {isSignedIn && displayName && (
          <p className="text-xl font-semibold">Welcome back, {displayName}.</p>
        )}
        <p className="text-sm font-semibold uppercase tracking-wide">
          Legal research made understandable
        </p>
        <h1 className="text-4xl font-bold">
          Start with your situation. Understand the sources.
        </h1>
        <p className="max-w-2xl text-lg">
          Jurix explains statutes and court opinions in plain language, with a
          citation on every sentence, so you can check the original sources
          yourself.
        </p>
        <DisclaimerBanner />
        <p>
          Jurix is not a lawyer. It cannot recommend what you should do or
          guarantee that a source is current.
        </p>
        <nav className="flex min-h-12 flex-wrap gap-4" aria-label="Get started">
          {isSignedIn ? (
            <>
              <Link
                data-tour="start-research"
                className="rounded-lg bg-blue-700 px-5 py-3 font-semibold text-white"
                href="/research"
              >
                Start research
              </Link>
              <Link
                data-tour="research-results"
                className="rounded-lg border px-5 py-3 font-semibold"
                href="/research/results"
              >
                Your research results
              </Link>
            </>
          ) : (
            <Link
              className="rounded-lg bg-blue-700 px-5 py-3 font-semibold text-white"
              href="/authentication/sign-up"
            >
              Create account
            </Link>
          )}
        </nav>
        <AdminLinks />
      </section>
      <section
        className="grid gap-6 sm:grid-cols-3"
        aria-label="How research works"
      >
        <div>
          <h2 className="font-bold">1. Set your scope</h2>
          <p>Select a jurisdiction and issue category.</p>
        </div>
        <div>
          <h2 className="font-bold">2. Describe the situation</h2>
          <p>
            Jurix extracts the facts from your description, and you review and
            correct them before anything else happens.
          </p>
        </div>
        <div>
          <h2 className="font-bold">3. Check the evidence</h2>
          <p>
            Every sentence of the answer cites a source, and each citation opens
            the exact source text.
          </p>
        </div>
      </section>
      <footer>
        <Link className="underline" href="/terms">
          Read the research terms
        </Link>
      </footer>
      {isSignedIn && touring && <Walkthrough onClose={closeTour} />}
    </main>
  );
}
