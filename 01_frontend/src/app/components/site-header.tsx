"use client";

import { useAuth, useClerk } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState } from "react";
import { apiRequest } from "@/lib/api";
import { clearLastFailure } from "@/lib/failure-context";
import { escapeBelongsToDialog } from "@/lib/modal";
import { getSettings } from "@/lib/settings";

type NavLink = { href: string; label: string; tour?: string };
type Account = { userId: string | null | undefined; name: string | null; admin: boolean };

const PRIMARY_LINKS: NavLink[] = [
  { href: "/research", label: "Research" },
  { href: "/matters", label: "Matters", tour: "nav-matters" },
  { href: "/documents", label: "Documents", tour: "nav-documents" },
  { href: "/settings", label: "Settings", tour: "nav-settings" },
];
const RESEARCH_LINKS: NavLink[] = [
  { href: "/research", label: "Start research" },
  { href: "/research/results", label: "Research results" },
  { href: "/research/history", label: "Past searches" },
];
const ADMIN_LINK: NavLink = { href: "/admin/statute-status", label: "Admin" };

function isCurrent(pathname: string, href: string) {
  const section = `/${href.split("/")[1]}`;
  return pathname === section || pathname.startsWith(`${section}/`);
}

function ResearchNavigation({ pathname, onNavigate }: {
  pathname: string;
  onNavigate?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !root.current?.contains(event.target)) setOpen(false);
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape" && !escapeBelongsToDialog(event, root.current)) {
        setOpen(false);
        toggle.current?.focus();
      }
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  return (
    <div ref={root} className="jx-research-nav" onBlur={(event) => {
      if (event.relatedTarget instanceof Node && !root.current?.contains(event.relatedTarget)) setOpen(false);
    }}>
      <Link href="/research" aria-current={isCurrent(pathname, "/research") ? "page" : undefined} onClick={onNavigate}>
        Research
      </Link>
      <button ref={toggle} type="button" className="jx-research-toggle"
        aria-label="Research menu" aria-expanded={open} aria-controls={id}
        onClick={() => setOpen((value) => !value)}>
        <span aria-hidden="true">▾</span>
      </button>
      {open && <div id={id} className="jx-research-menu">
        {RESEARCH_LINKS.map((link) => (
          <Link key={link.href} href={link.href}
            aria-current={pathname === link.href || (link.href !== "/research" && pathname.startsWith(`${link.href}/`)) ? "page" : undefined}
            onClick={() => { setOpen(false); onNavigate?.(); }}>
            {link.label}
          </Link>
        ))}
      </div>}
    </div>
  );
}

export function SiteHeader() {
  const { getToken, isLoaded, isSignedIn, userId } = useAuth();
  const { signOut } = useClerk();
  const pathname = usePathname();
  const [account, setAccount] = useState<Account | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const signedIn = isLoaded && isSignedIn;
  const hidden = pathname.startsWith("/authentication");

  useEffect(() => {
    if (!isLoaded || !isSignedIn || hidden) return;
    let active = true;
    async function load() {
      try {
        const token = await getToken();
        const [me, settings] = await Promise.allSettled([apiRequest("/auth/me", token), getSettings(token)]);
        if (!active) return;
        const next: Account = {
          userId,
          name:
            (settings.status === "fulfilled" && settings.value.display_name) ||
            (me.status === "fulfilled" && me.value.email) ||
            null,
          admin: me.status === "fulfilled" && me.value.role === "admin",
        };
        setAccount((previous) => previous !== null && previous.userId === next.userId && previous.name === next.name && previous.admin === next.admin ? previous : next);
      } catch {
        if (active) setAccount(null);
      }
    }
    void load();
    return () => { active = false; };
  }, [getToken, isLoaded, isSignedIn, userId, hidden]);

  useEffect(() => {
    if (!menuOpen) return;
    function escape(event: KeyboardEvent) {
      if (event.key !== "Escape" || document.querySelector("#jx-mobile-nav .jx-research-menu")) return;
      if (escapeBelongsToDialog(event, menuButton.current)) return;
      setMenuOpen(false);
      menuButton.current?.focus();
    }
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [menuOpen]);

  const currentAccount = account?.userId === userId ? account : null;
  const links = signedIn ? [...PRIMARY_LINKS, ...(currentAccount?.admin ? [ADMIN_LINK] : [])] : [];
  const name = signedIn ? currentAccount?.name : null;

  function leave() {
    clearLastFailure();
    void signOut({ redirectUrl: "/" });
  }

  if (hidden) return null;

  return (
    <header className="jx-header">
      <div className="jx-container">
        <div className="jx-header-row">
          <Link href="/" className="jx-brand">
            <span className="jx-seal" aria-hidden="true">§</span>
            Jurix
          </Link>
          {signedIn && <nav aria-label="Primary" className="jx-nav">
            {links.map((link) => link.href === "/research" ? (
              <ResearchNavigation key={`${pathname}:${link.href}`} pathname={pathname} />
            ) : (
              <Link key={link.href} href={link.href} data-tour={link.tour}
                aria-current={isCurrent(pathname, link.href) ? "page" : undefined}>
                {link.label}
              </Link>
            ))}
          </nav>}
          {isLoaded && <div className="jx-account">
            {signedIn ? <>
              {name && <span>{name}</span>}
              <button type="button" className="jx-btn jx-btn-sm" onClick={leave}>Sign out</button>
            </> : (
              <Link href="/authentication/sign-in" className="jx-btn jx-btn-sm jx-btn-primary">Sign in</Link>
            )}
          </div>}
          {isLoaded && <button ref={menuButton} type="button" className="jx-btn jx-btn-sm jx-menu-button"
            aria-expanded={menuOpen} aria-controls="jx-mobile-nav"
            onClick={() => setMenuOpen((open) => !open)}>
            {menuOpen ? "Close" : "Menu"}
          </button>}
        </div>
        {isLoaded && menuOpen && <nav id="jx-mobile-nav" aria-label="Primary" className="jx-mobile-nav" data-open="true">
          {links.map((link) => link.href === "/research" ? (
            <ResearchNavigation key={`${pathname}:${link.href}`} pathname={pathname} onNavigate={() => setMenuOpen(false)} />
          ) : (
            <Link key={link.href} href={link.href}
              aria-current={isCurrent(pathname, link.href) ? "page" : undefined}
              onClick={() => setMenuOpen(false)}>
              {link.label}
            </Link>
          ))}
          {signedIn ? (
            <button type="button" onClick={leave}>{name ? `Sign out (${name})` : "Sign out"}</button>
          ) : (
            <Link href="/authentication/sign-in" onClick={() => setMenuOpen(false)}>Sign in</Link>
          )}
        </nav>}
      </div>
    </header>
  );
}
