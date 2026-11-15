"use client";

import { useAuth, useClerk } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import { getSettings } from "@/lib/settings";

// The header on every page (US-03-B-01, T-104): the Jurix link, the primary links (Admin only for
// administrators), the signed-in name and Sign out, or Sign in when signed out. Below 768 px the
// links and the account fold into the Menu button. The row has a fixed height so the page does
// not jump when Clerk finishes loading.

type NavLink = { href: string; label: string; tour?: string };
type Account = { name: string | null; admin: boolean };

const PRIMARY_LINKS: NavLink[] = [
  { href: "/research", label: "Research" },
  { href: "/matters", label: "Matters", tour: "nav-matters" },
  { href: "/documents", label: "Documents", tour: "nav-documents" },
  { href: "/settings", label: "Settings", tour: "nav-settings" },
];

const ADMIN_LINK: NavLink = { href: "/admin/statute-status", label: "Admin" };

function isCurrent(pathname: string, href: string) {
  const section = `/${href.split("/")[1]}`;
  return pathname === section || pathname.startsWith(`${section}/`);
}

export function SiteHeader() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const { signOut } = useClerk();
  const pathname = usePathname();
  const [account, setAccount] = useState<Account | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const signedIn = isLoaded && isSignedIn;

  useEffect(() => {
    if (!isLoaded || !isSignedIn) return;
    let active = true;
    async function load() {
      const token = await getToken();
      const [me, settings] = await Promise.allSettled([apiRequest("/auth/me", token), getSettings(token)]);
      if (!active) return;
      setAccount({
        name:
          (settings.status === "fulfilled" && settings.value.display_name) ||
          (me.status === "fulfilled" && me.value.email) ||
          null,
        admin: me.status === "fulfilled" && me.value.role === "admin",
      });
    }
    load();
    return () => {
      active = false;
    };
  }, [getToken, isLoaded, isSignedIn]);

  const links = signedIn ? [...PRIMARY_LINKS, ...(account?.admin ? [ADMIN_LINK] : [])] : [];
  const name = signedIn ? account?.name : null;

  return (
    <header className="jx-header">
      <div className="jx-container">
        <div className="jx-header-row">
          <Link href="/" className="jx-brand">
            <span className="jx-seal" aria-hidden="true">
              §
            </span>
            Jurix
          </Link>
          {signedIn && (
            <nav aria-label="Primary" className="jx-nav">
              {links.map((link) => (
                <Link
                  key={link.href}
                  href={link.href}
                  data-tour={link.tour}
                  aria-current={isCurrent(pathname, link.href) ? "page" : undefined}
                >
                  {link.label}
                </Link>
              ))}
            </nav>
          )}
          {isLoaded && (
            <div className="jx-account">
              {signedIn ? (
                <>
                  {name && <span>{name}</span>}
                  <button type="button" className="jx-btn jx-btn-sm" onClick={() => signOut({ redirectUrl: "/" })}>
                    Sign out
                  </button>
                </>
              ) : (
                <Link href="/authentication/sign-in" className="jx-btn jx-btn-sm jx-btn-primary">
                  Sign in
                </Link>
              )}
            </div>
          )}
          {isLoaded && (
            <button
              type="button"
              className="jx-btn jx-btn-sm jx-menu-button"
              aria-expanded={menuOpen}
              aria-controls="jx-mobile-nav"
              onClick={() => setMenuOpen((open) => !open)}
            >
              {menuOpen ? "Close" : "Menu"}
            </button>
          )}
        </div>
        {isLoaded && menuOpen && (
          <nav id="jx-mobile-nav" aria-label="Primary" className="jx-mobile-nav" data-open="true">
            {links.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                aria-current={isCurrent(pathname, link.href) ? "page" : undefined}
                onClick={() => setMenuOpen(false)}
              >
                {link.label}
              </Link>
            ))}
            {signedIn ? (
              <button type="button" onClick={() => signOut({ redirectUrl: "/" })}>
                {name ? `Sign out (${name})` : "Sign out"}
              </button>
            ) : (
              <Link href="/authentication/sign-in" onClick={() => setMenuOpen(false)}>
                Sign in
              </Link>
            )}
          </nav>
        )}
      </div>
    </header>
  );
}
