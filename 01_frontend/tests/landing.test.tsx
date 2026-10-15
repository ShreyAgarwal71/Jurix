import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Home from "../src/app/page";

const mocks = vi.hoisted(() => ({
  signedIn: false,
  role: "user",
  getToken: async () => "test-token",
  apiRequest: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: mocks.signedIn, getToken: mocks.getToken }),
}));
vi.mock("../src/lib/api", () => ({ apiRequest: mocks.apiRequest }));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

afterEach(cleanup);
beforeEach(() => {
  mocks.signedIn = false;
  mocks.role = "user";
  mocks.apiRequest.mockReset();
  // GET /auth/me, the only request the home page makes
  mocks.apiRequest.mockImplementation(async () => ({ role: mocks.role }));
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

  it("links a signed-in user to their research results", () => {
    mocks.signedIn = true;
    render(<Home />);
    const link = screen.getByRole("link", { name: "Your research results" });
    expect(link.getAttribute("href")).toBe("/research/results");
  });

  it("links an administrator to every admin page", async () => {
    mocks.signedIn = true;
    mocks.role = "admin";
    render(<Home />);
    const status = await screen.findByRole("link", { name: "Case-law corpus status" });
    expect(status.getAttribute("href")).toBe("/admin/case-law-status");
    expect(screen.getByRole("link", { name: "Statute corpus status" }).getAttribute("href")).toBe(
      "/admin/statute-status",
    );
    expect(screen.getByRole("link", { name: "Retrieval benchmark" }).getAttribute("href")).toBe(
      "/admin/retrieval-benchmark",
    );
  });

  it("shows no admin links to a user who is not an administrator", async () => {
    mocks.signedIn = true;
    render(<Home />);
    await vi.waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith("/auth/me", "test-token"));
    expect(screen.queryByRole("navigation", { name: "Admin" })).toBeNull();
  });

  it("asks nothing about the role of a signed-out visitor", () => {
    render(<Home />);
    expect(mocks.apiRequest).not.toHaveBeenCalled();
    expect(screen.queryByRole("link", { name: "Your research results" })).toBeNull();
  });
});
