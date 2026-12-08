"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

const KEY = "jurix-from-history";

export function rememberHistoryOpen(href: string) {
  sessionStorage.setItem(KEY, href);
}

function fromHistory() {
  return sessionStorage.getItem(KEY) === window.location.pathname + window.location.search;
}

const noChange = () => () => {};

export function BackToHistory() {
  const show = useSyncExternalStore(noChange, fromHistory, () => false);

  if (!show) {
    return null;
  }

  return <BackToHistoryLink />;
}

export function BackToHistoryLink() {
  return (
    <Link href="/research/history" className="jx-link jx-back-link">
      ← Back to past searches
    </Link>
  );
}
