import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Home from "../src/app/page";

const mocks = vi.hoisted(() => ({
  signedIn: false,
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

afterEach(cleanup);
beforeEach(() => {
  mocks.signedIn = false;
});

describe("landing page", () => {
  it("offers Create account below the disclaimer when signed out", () => {
    render(<Home />);
    const link = screen.getByRole("link", { name: "Create account" });
    expect(link.getAttribute("href")).toBe("/authentication/sign-up");
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Start research" })).toBeNull();
    // US-01-B criterion 1: the disclaimer comes before any signup button
    const banner = screen.getByLabelText("Research disclaimer");
    expect(
      banner.compareDocumentPosition(link) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("offers Start research instead when signed in", () => {
    mocks.signedIn = true;
    render(<Home />);
    const link = screen.getByRole("link", { name: "Start research" });
    expect(link.getAttribute("href")).toBe("/research");
    expect(screen.queryByRole("link", { name: "Create account" })).toBeNull();
  });

  it("says what Jurix does, not that it is being built", () => {
    const { container } = render(<Home />);
    expect(container.textContent).toContain("a citation on every sentence");
    expect(container.textContent).not.toContain("being built");
  });
});
