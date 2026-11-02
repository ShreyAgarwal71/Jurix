"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";

// Links to the /admin pages, shown on the home page to administrators only. No other page links
// to them, so without this an admin has to type each address. The pages check the role
// themselves (the API answers 403 admin_required), so hiding the links is for tidiness, not
// security. Anything that goes wrong while checking the role just leaves the links out.

const ADMIN_PAGES = [
  { href: "/admin/case-law-status", label: "Case-law corpus status" },
  { href: "/admin/statute-status", label: "Statute corpus status" },
  { href: "/admin/retrieval-benchmark", label: "Retrieval benchmark" },
  { href: "/admin/evaluation", label: "Evaluation runs" },
];

// What GET /auth/me says about the signed-in user; only the role matters here.
type Account = { role: string };

export function AdminLinks() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [isAdmin, setIsAdmin] = useState(false);

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      try {
        const account: Account = await apiRequest("/auth/me", await getToken());
        if (active) setIsAdmin(account.role === "admin");
      } catch {
        if (active) setIsAdmin(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  // a sign-out hides the links at once, without waiting for another check
  if (!isSignedIn || !isAdmin) return null;
  return (
    <nav aria-label="Admin" className="flex flex-wrap items-center gap-4 text-sm">
      <span className="font-semibold">Admin:</span>
      {ADMIN_PAGES.map((page) => (
        <Link key={page.href} className="underline" href={page.href}>
          {page.label}
        </Link>
      ))}
    </nav>
  );
}
