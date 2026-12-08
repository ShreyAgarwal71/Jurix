import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SiteShell } from "../src/app/components/site-shell";
import { THEME_SCRIPT, THEME_STORAGE_KEY } from "../src/lib/theme";

// Tests for the frame around every page and the theme before the first paint (US-03-B-01,
// T-105). Clerk and next/navigation are mocked, and the device's light/dark setting is set per
// test.

const mocks = vi.hoisted(() => ({ pathname: "/" }));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: false, getToken: async () => null }),
  useClerk: () => ({ signOut: vi.fn() }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

const ROUTES = [
  "/",
  "/research",
  "/research/results",
  "/research/answer",
  "/research/review/3",
  "/matters",
  "/matters/7",
  "/documents",
  "/documents/2",
  "/settings",
  "/sources/101",
  "/terms",
  "/admin/statute-status",
  "/admin/case-law-status",
  "/admin/retrieval-benchmark",
  "/admin/evaluation",
];

function renderAt(pathname: string) {
  mocks.pathname = pathname;
  return render(
    <SiteShell>
      <p>Page content</p>
    </SiteShell>,
  );
}

function deviceIsDark(dark: boolean) {
  window.matchMedia = vi.fn().mockReturnValue({ matches: dark }) as unknown as typeof window.matchMedia;
}

afterEach(cleanup);
beforeEach(() => {
  localStorage.clear();
  delete document.documentElement.dataset.theme;
  deviceIsDark(false);
});

describe("site frame", () => {
  it.each(ROUTES)("puts the header, the page and the footer on %s", (route) => {
    renderAt(route);
    expect(screen.getByRole("banner")).toBeTruthy();
    const footer = screen.getByRole("contentinfo");
    expect(within(footer).getByText("Research, not legal advice.")).toBeTruthy();
    expect(within(footer).getByRole("link", { name: "Research terms" }).getAttribute("href")).toBe("/terms");
    expect(document.getElementById("content")!.textContent).toBe("Page content");
  });

  it.each(["/authentication/sign-in", "/authentication/sign-up"])(
    "keeps %s in its own design, with the footer under it",
    (route) => {
      renderAt(route);
      expect(screen.getByText("Page content")).toBeTruthy();
      expect(screen.queryByRole("banner")).toBeNull();
      expect(screen.queryByRole("link", { name: "Skip to content" })).toBeNull();
      const footer = screen.getByRole("contentinfo");
      expect(within(footer).getByText("Research, not legal advice.")).toBeTruthy();
      expect(within(footer).getByRole("link", { name: "Research terms" }).getAttribute("href")).toBe("/terms");
    },
  );

  it.each(["/drafts/home", "/landing"])("leaves %s in its own design", (route) => {
    renderAt(route);
    expect(screen.getByText("Page content")).toBeTruthy();
    expect(screen.queryByRole("banner")).toBeNull();
    expect(screen.queryByRole("contentinfo")).toBeNull();
  });

  it("starts with a Skip to content link to the page container", () => {
    renderAt("/research");
    const skip = screen.getAllByRole("link")[0];
    expect(skip.textContent).toBe("Skip to content");
    expect(skip.getAttribute("href")).toBe("#content");
    expect(document.getElementById("content")!.className).toContain("jx-main");
    expect(document.querySelector("#content > .jx-container")).toBeTruthy();
  });
});

describe("theme before the first paint", () => {
  const runScript = () => new Function(THEME_SCRIPT)();

  it.each([
    ["dark", false, "dark"],
    ["light", true, "light"],
    ["system", true, "dark"],
    ["system", false, "light"],
  ])("sets data-theme from a saved %s theme (device dark: %s)", (saved, dark, expected) => {
    localStorage.setItem(THEME_STORAGE_KEY, saved);
    deviceIsDark(dark);
    runScript();
    expect(document.documentElement.dataset.theme).toBe(expected);
  });

  it("starts in light when nothing is saved yet, even on a dark device", () => {
    deviceIsDark(true);
    runScript();
    expect(document.documentElement.dataset.theme).toBe("light");
  });
});
