"use client";

import { useAuth, useClerk } from "@clerk/nextjs";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { apiRequest } from "@/lib/api";
import { clearLastFailure } from "@/lib/failure-context";
import { escapeBelongsToDialog } from "@/lib/modal";
import { HISTORY_DELETED, historyHref, loadHistory, type HistoryEntry } from "@/lib/research-history";
import { getSettings } from "@/lib/settings";
import { applyTheme } from "@/lib/theme";
import { ErrorNotice } from "./error-notice";
import { Dialog } from "./ui";

type NavLink = { href: string; label: string; tour?: string };
type Account = { userId: string | null | undefined; name: string | null; email: string | null; scope: string | null; admin: boolean };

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
const JURISDICTIONS: Partial<Record<string, string>> = { "US-IN": "Indiana", "US-FED": "Federal" };
const COLLAPSED_KEY = "jurix-sidebar-collapsed";
const collapseListeners = new Set<() => void>();

function watchCollapsed(listener: () => void) {
  collapseListeners.add(listener);
  return () => { collapseListeners.delete(listener); };
}

function readCollapsed() {
  return localStorage.getItem(COLLAPSED_KEY) === "true";
}

function setCollapsed(collapsed: boolean) {
  localStorage.setItem(COLLAPSED_KEY, String(collapsed));
  collapseListeners.forEach((listener) => listener());
}

const ICONS: Record<string, React.ReactNode> = {
  "/research": <><circle cx="11" cy="11" r="7" /><line x1="21" y1="21" x2="16.65" y2="16.65" /></>,
  "/matters": <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />,
  "/documents": <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><polyline points="14 2 14 8 20 8" /><line x1="8" y1="13" x2="16" y2="13" /><line x1="8" y1="17" x2="13" y2="17" /></>,
  "/settings": <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" /></>,
  "/admin/statute-status": <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />,
};

function NavIcon({ href }: { href: string }) {
  return (
    <svg className="jx-nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[href]}
    </svg>
  );
}

function BrandMark() {
  return (
    <svg className="jx-brand-mark" viewBox="3.57 -0.62 21 21" aria-hidden="true">
      <g transform="rotate(45 12 12)">
        <rect className="jx-brand-blue" x="11" y="8" width="2" height="14" rx="1" />
        <rect className="jx-brand-blue" x="8" y="3" width="8" height="5" rx="1" />
        <rect className="jx-brand-blue" x="6.6" y="1.8" width="2.2" height="7.4" rx="1" />
        <rect className="jx-brand-blue" x="15.2" y="1.8" width="2.2" height="7.4" rx="1" />
      </g>
    </svg>
  );
}

function isCurrent(pathname: string, href: string) {
  const section = `/${href.split("/")[1]}`;
  return pathname === section || pathname.startsWith(`${section}/`);
}

function ResearchNavigation({ pathname, onNavigate, collapsed }: {
  pathname: string;
  onNavigate?: () => void;
  collapsed?: boolean;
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
      <Link href="/research" aria-current={isCurrent(pathname, "/research") ? "page" : undefined} onClick={onNavigate}
        title={collapsed ? "Research" : undefined}>
        <NavIcon href="/research" />
        Research
      </Link>
      <button ref={toggle} type="button" className="jx-research-toggle"
        aria-label="Research menu" aria-expanded={open} aria-controls={id}
        onClick={() => setOpen((value) => !value)}>
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
          strokeLinejoin="round" aria-hidden="true"><polyline points="6 9 12 15 18 9" /></svg>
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

function RecentSearches({ pathname }: { pathname: string }) {
  const { getToken } = useAuth();
  const [entries, setEntries] = useState<HistoryEntry[]>([]);
  const [more, setMore] = useState(false);
  const [version, setVersion] = useState(0);
  const [deleting, setDeleting] = useState<HistoryEntry | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const id = useId();

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const page = await loadHistory(await getToken());
        const next = page.queries;
        if (active) setMore(page.next_cursor !== null);
        if (active) setEntries((previous) => previous.map((entry) => entry.query_id).join() === next.map((entry) => entry.query_id).join() ? previous : next);
      } catch {
        if (active) setEntries((previous) => previous.length ? [] : previous);
        if (active) setMore(false);
      }
    }
    void load();
    return () => { active = false; };
  }, [getToken, pathname, version]);

  function ask(entry: HistoryEntry) {
    setError(null);
    setDeleting(entry);
  }

  async function remove() {
    if (!deleting || saving) return;
    setSaving(true);
    setError(null);
    try {
      await apiRequest(`/research/queries/${encodeURIComponent(deleting.query_id)}`, await getToken(), { method: "DELETE" });
      const viewing = window.location.href.includes(deleting.query_id);
      window.dispatchEvent(new CustomEvent(HISTORY_DELETED, { detail: deleting.query_id }));
      setDeleting(null);
      setVersion((value) => value + 1);
      if (viewing) window.location.reload();
    } catch (value) {
      setError(value instanceof Error ? value : new Error("Your history could not be deleted. Try again."));
    } finally {
      setSaving(false);
    }
  }

  if (!entries.length) return null;

  return (
    <div className="jx-recent-block">
      <p id={id} className="jx-sidebar-section-label">Recent</p>
      <nav aria-labelledby={id} className="jx-history-list">
        {entries.map((entry) => (
          <div key={entry.query_id} className="jx-history-row">
            <Link href={historyHref(entry)} className="jx-history-item" title={entry.description_first_line}>
              {entry.description_first_line}
            </Link>
            <button type="button" className="jx-history-delete" aria-label={`Delete: ${entry.description_first_line}`}
              title="Delete" onClick={() => ask(entry)}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round"
                strokeLinejoin="round" aria-hidden="true">
                <polyline points="3 6 5 6 21 6" />
                <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                <path d="M10 11v6M14 11v6M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2" />
              </svg>
            </button>
          </div>
        ))}
      </nav>
      {more && <Link href="/research/history" className="jx-history-all">All past searches</Link>}
      {deleting && (
        <Dialog
          open
          onClose={() => setDeleting(null)}
          title="Delete this research request?"
          actions={
            <>
              <button type="button" className="jx-btn" disabled={saving} onClick={() => setDeleting(null)}>
                Cancel
              </button>
              <button type="button" className="jx-btn jx-btn-danger jx-btn-solid" disabled={saving} onClick={() => void remove()}>
                {saving ? "Deleting…" : "Delete research request"}
              </button>
            </>
          }
        >
          <p>{deleting.description_first_line}</p>
          <p>This permanently deletes the request, its facts, search results and answers.</p>
          {deleting.saved_in_matters.length > 0 && (
            <p>
              This request is saved in a matter. Its saved answers and origin links will also be removed; the matters
              themselves are kept.
            </p>
          )}
          <ErrorNotice error={error} />
        </Dialog>
      )}
    </div>
  );
}

export function SiteHeader() {
  const { getToken, isLoaded, isSignedIn, userId } = useAuth();
  const clerk = useClerk();
  const pathname = usePathname();
  const [account, setAccount] = useState<Account | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const collapsed = useSyncExternalStore(watchCollapsed, readCollapsed, () => false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const signedIn = isLoaded && isSignedIn;
  const signedOut = isLoaded && !isSignedIn;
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
          name: (settings.status === "fulfilled" && settings.value.display_name?.trim()) || null,
          email: (me.status === "fulfilled" && me.value.email) || null,
          scope: (settings.status === "fulfilled" && JURISDICTIONS[settings.value.default_jurisdiction ?? ""]) || null,
          admin: me.status === "fulfilled" && me.value.role === "admin",
        };
        setAccount((previous) => previous !== null && previous.userId === next.userId && previous.name === next.name && previous.email === next.email && previous.scope === next.scope && previous.admin === next.admin ? previous : next);
      } catch {
        if (active) setAccount(null);
      }
    }
    void load();
    return () => { active = false; };
  }, [getToken, isLoaded, isSignedIn, userId, hidden, pathname]);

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
  const name = signedIn ? currentAccount?.name || clerk.user?.fullName?.trim() || currentAccount?.email : null;
  const scope = signedIn ? currentAccount?.scope : null;

  function leave() {
    clearLastFailure();
    applyTheme("light");
    void clerk.signOut({ redirectUrl: "/" });
  }

  if (hidden) return null;

  return (
    <header className="jx-header" data-collapsed={(collapsed && !signedOut) || undefined}
      data-signed-out={signedOut || undefined}>
      <div className="jx-header-row">
        <Link href="/" className="jx-brand" aria-label="Jurix home">
          <BrandMark />
          Jurix
        </Link>
        <button type="button" className="jx-sidebar-toggle"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed}
          title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          onClick={() => setCollapsed(!collapsed)}>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round"
            strokeLinejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2" /><line x1="9" y1="4" x2="9" y2="20" /></svg>
        </button>
        {isLoaded && <button ref={menuButton} type="button" className="jx-btn jx-btn-sm jx-menu-button"
          aria-expanded={menuOpen} aria-controls="jx-mobile-nav"
          onClick={() => setMenuOpen((open) => !open)}>
          {menuOpen ? "Close" : "Menu"}
        </button>}
      </div>
      {signedIn && <nav aria-label="Primary" className="jx-nav">
        {links.map((link) => link.href === "/research" ? (
          <ResearchNavigation key={`${pathname}:${link.href}`} pathname={pathname} collapsed={collapsed} />
        ) : (
          <Link key={link.href} href={link.href} data-tour={link.tour}
            title={collapsed ? link.label : undefined}
            aria-current={isCurrent(pathname, link.href) ? "page" : undefined}>
            <NavIcon href={link.href} />
            {link.label}
          </Link>
        ))}
      </nav>}
      {signedIn && <RecentSearches pathname={pathname} />}
      {isLoaded && <div className="jx-sidebar-foot">
        <div className="jx-account">
          {signedIn ? <>
            <span className="jx-user-meta">
              {name && <span className="jx-user-name">{name}</span>}
              {scope && <span className="jx-user-role">Default: {scope}</span>}
            </span>
            <button type="button" className="jx-btn jx-btn-sm" onClick={leave}>Sign out</button>
          </> : (
            <Link href="/authentication/sign-in" className="jx-btn jx-btn-sm jx-btn-primary">Sign in</Link>
          )}
        </div>
      </div>}
      {isLoaded && menuOpen && <nav id="jx-mobile-nav" aria-label="Primary" className="jx-mobile-nav" data-open="true">
        {links.map((link) => link.href === "/research" ? (
          <ResearchNavigation key={`${pathname}:${link.href}`} pathname={pathname} onNavigate={() => setMenuOpen(false)} />
        ) : (
          <Link key={link.href} href={link.href}
            aria-current={isCurrent(pathname, link.href) ? "page" : undefined}
            onClick={() => setMenuOpen(false)}>
            <NavIcon href={link.href} />
            {link.label}
          </Link>
        ))}
        {signedIn ? (
          <button type="button" onClick={leave}>{name ? `Sign out (${name})` : "Sign out"}</button>
        ) : (
          <Link href="/authentication/sign-in" onClick={() => setMenuOpen(false)}>Sign in</Link>
        )}
      </nav>}
    </header>
  );
}
