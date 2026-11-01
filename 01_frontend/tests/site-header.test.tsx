import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SiteHeader } from "../src/app/components/site-header";

const mocks = vi.hoisted(() => ({
  signedIn: false,
  pathname: "/",
  signOut: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn }),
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

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.signedIn = false;
  mocks.pathname = "/";
});

describe("site header", () => {
  it("offers Sign in to a signed-out visitor", () => {
    render(<SiteHeader />);
    const link = screen.getByRole("link", { name: "Sign in" });
    expect(link.getAttribute("href")).toBe("/authentication/sign-in");
    expect(screen.queryByRole("button", { name: "Sign out" })).toBeNull();
  });

  it("offers Sign out to a signed-in user, which lands on the homepage", () => {
    mocks.signedIn = true;
    mocks.pathname = "/research";
    render(<SiteHeader />);
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    expect(mocks.signOut).toHaveBeenCalledWith({ redirectUrl: "/" });
  });

  it("links a signed-in user to their matters", () => {
    mocks.signedIn = true;
    render(<SiteHeader />);
    expect(screen.getByRole("link", { name: "Matters" }).getAttribute("href")).toBe("/matters");
  });

  it("stays off the authentication pages", () => {
    mocks.signedIn = true;
    mocks.pathname = "/authentication/sign-in";
    const { container } = render(<SiteHeader />);
    expect(container.innerHTML).toBe("");
  });
});
