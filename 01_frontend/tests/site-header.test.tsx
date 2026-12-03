import { readFileSync } from "node:fs";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SiteHeader } from "../src/app/components/site-header";
import { getLastFailure, recordFailure } from "../src/lib/failure-context";

// Tests for the header on every page (US-03-B-01, T-105). Clerk, next/link, next/navigation and
// the account requests are mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({
  signedIn: false,
  pathname: "/",
  role: "user",
  signOut: vi.fn(),
  apiRequest: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: async () => "token" }),
  useClerk: () => ({ signOut: mocks.signOut }),
}));
vi.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

function primaryLinks() {
  const nav = screen.getByRole("navigation", { name: "Primary" });
  return within(nav)
    .getAllByRole("link")
    .map((link) => [link.textContent, link.getAttribute("href")]);
}

async function renderSignedIn() {
  mocks.signedIn = true;
  render(<SiteHeader />);
  await screen.findByText("Rachel");
}

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = false;
  mocks.pathname = "/";
  mocks.role = "user";
  mocks.apiRequest.mockImplementation(async (path: string) =>
    path === "/auth/me"
      ? { email: "rachel@example.com", role: mocks.role }
      : { email: "rachel@example.com", display_name: "Rachel", theme: "system" },
  );
});

describe("site header", () => {
  it("lists Research, Matters, Documents and Settings in that order for a signed-in user", async () => {
    await renderSignedIn();
    expect(primaryLinks()).toEqual([
      ["Research", "/research"],
      ["Matters", "/matters"],
      ["Documents", "/documents"],
      ["Settings", "/settings"],
    ]);
    expect(screen.getByRole("link", { name: /Jurix/ }).getAttribute("href")).toBe("/");
  });

  it("keeps the Research link and opens history with keyboard dismissal", async () => {
    mocks.pathname = "/research/history/answer/42";
    await renderSignedIn();
    expect(screen.getByRole("link", { name: "Research" }).getAttribute("href")).toBe("/research");
    const toggle = screen.getByRole("button", { name: "Research menu" });
    fireEvent.click(toggle);
    const history = screen.getByRole("link", { name: "Past searches" });
    expect(history.getAttribute("href")).toBe("/research/history");
    expect(history.getAttribute("aria-current")).toBe("page");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("link", { name: "Past searches" })).toBeNull();
    expect(document.activeElement).toBe(toggle);
  });

  it("opens history on mobile and closes navigation after selecting it", async () => {
    await renderSignedIn();
    const menu = screen.getByRole("button", { name: "Menu" });
    fireEvent.click(menu);
    const mobile = document.getElementById("jx-mobile-nav")!;
    fireEvent.click(within(mobile).getByRole("button", { name: "Research menu" }));
    fireEvent.click(within(mobile).getByRole("link", { name: "Past searches" }));
    expect(document.getElementById("jx-mobile-nav")).toBeNull();
    expect(menu.getAttribute("aria-expanded")).toBe("false");
  });

  it("adds Admin last for an administrator", async () => {
    mocks.role = "admin";
    await renderSignedIn();
    expect(primaryLinks().at(-1)).toEqual(["Admin", "/admin/statute-status"]);
    expect(primaryLinks()).toHaveLength(5);
  });

  it("shows no Admin link to a user who is not an administrator", async () => {
    await renderSignedIn();
    expect(screen.queryByRole("link", { name: "Admin" })).toBeNull();
  });

  it("shows no Admin link when the role can't be loaded", async () => {
    mocks.apiRequest.mockImplementation(async (path: string) => {
      if (path === "/auth/me") throw new Error("offline");
      return { display_name: "Rachel" };
    });
    await renderSignedIn();
    expect(screen.queryByRole("link", { name: "Admin" })).toBeNull();
  });

  it("shows the signed-in name and Sign out, which lands on the homepage", async () => {
    await renderSignedIn();
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    recordFailure("network_error", "header-sign-out");
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(getLastFailure()).toBeNull();
    expect(mocks.signOut).toHaveBeenCalledWith({ redirectUrl: "/" });
  });

  it("falls back to the email when there is no display name", async () => {
    mocks.apiRequest.mockImplementation(async (path: string) =>
      path === "/auth/me" ? { email: "rachel@example.com", role: "user" } : { display_name: null },
    );
    mocks.signedIn = true;
    render(<SiteHeader />);
    expect(await screen.findByText("rachel@example.com")).toBeTruthy();
  });

  it("offers Sign in and none of the account links to a signed-out visitor", () => {
    render(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Sign in" }).getAttribute("href")).toBe("/authentication/sign-in");
    expect(screen.queryByRole("navigation", { name: "Primary" })).toBeNull();
    for (const name of ["Research", "Matters", "Documents", "Settings", "Admin"]) {
      expect(screen.queryByRole("link", { name })).toBeNull();
    }
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });

  it("marks the link of the section the page is in", async () => {
    mocks.pathname = "/matters/7";
    await renderSignedIn();
    expect(screen.getByRole("link", { name: "Matters" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByRole("link", { name: "Research" }).getAttribute("aria-current")).toBeNull();
  });

  it("opens every link and Sign out from the Menu button, and closes it after a link", async () => {
    mocks.role = "admin";
    await renderSignedIn();
    await screen.findByRole("link", { name: "Admin" });
    const menu = screen.getByRole("button", { name: "Menu" });
    expect(menu.getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(menu);
    expect(menu.getAttribute("aria-expanded")).toBe("true");
    expect(menu.textContent).toBe("Close");
    const mobile = document.getElementById("jx-mobile-nav")!;
    expect(within(mobile).getAllByRole("link").map((link) => link.textContent)).toEqual([
      "Research",
      "Matters",
      "Documents",
      "Settings",
      "Admin",
    ]);
    recordFailure("network_error", "mobile-sign-out");
    fireEvent.click(within(mobile).getByRole("button", { name: "Sign out (Rachel)" }));
    expect(getLastFailure()).toBeNull();
    expect(mocks.signOut).toHaveBeenCalledWith({ redirectUrl: "/" });

    fireEvent.click(within(mobile).getByRole("link", { name: "Documents" }));
    expect(document.getElementById("jx-mobile-nav")).toBeNull();
    expect(menu.getAttribute("aria-expanded")).toBe("false");
  });

  it("offers Sign in from the Menu button to a signed-out visitor", () => {
    render(<SiteHeader />);
    fireEvent.click(screen.getByRole("button", { name: "Menu" }));
    const mobile = document.getElementById("jx-mobile-nav")!;
    expect(within(mobile).getAllByRole("link").map((link) => link.textContent)).toEqual(["Sign in"]);
  });

  it("shows the Menu button instead of the links and account below 1024 px", () => {
    const css = readFileSync("src/app/components/ui/ui.css", "utf8");
    const phone = css.slice(css.indexOf("@media (max-width: 1023px)"));
    expect(css).toMatch(/\.jx-header \.jx-menu-button \{ display: none; \}/);
    expect(phone).toMatch(/\.jx-header \.jx-nav,\s*\.jx-header \.jx-account \{ display: none; \}/);
    expect(phone).toMatch(/\.jx-header \.jx-menu-button \{ display: inline-flex;/);
    expect(phone).toMatch(/min-height: 44px;/);
  });
});
