import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SignOutButton } from "../src/app/components/sign-out-button";
import { clearLastFailure, getLastFailure, recordFailure } from "../src/lib/failure-context";

const mocks = vi.hoisted(() => ({ signOut: vi.fn(), signedIn: true }));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isSignedIn: mocks.signedIn }),
  useClerk: () => ({ signOut: mocks.signOut }),
}));
afterEach(() => {cleanup(); clearLastFailure(); vi.clearAllMocks(); mocks.signedIn = true;});
it("clears diagnostics before sign-out redirects", () => {
  recordFailure("source_not_found", "req-private");
  mocks.signOut.mockImplementation(() => {
    expect(getLastFailure()).toBeNull();
    expect(sessionStorage.getItem("jurix:last-failure")).toBeNull();
    return Promise.resolve();
  });
  render(<SignOutButton />);
  fireEvent.click(screen.getByRole("button", {name: "Sign out"}));
  expect(mocks.signOut).toHaveBeenCalledWith({redirectUrl: "/"});
});
it("does not show a sign-out button when signed out", () => {
  mocks.signedIn = false;
  render(<SignOutButton />);
  expect(screen.queryByRole("button")).toBeNull();
});
