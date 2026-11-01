import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MatterPage from "../src/app/matters/[matterId]/page";
import { ApiError } from "../src/lib/api";

// Tests for /matters/{id} (US-01-F). Clerk, next/link, next/navigation and the matter requests
// are mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getMatter: vi.fn(),
  getMatterItems: vi.fn(),
  matterId: "matter-1",
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("next/navigation", () => ({
  useParams: () => ({ matterId: mocks.matterId }),
}));
vi.mock("../src/lib/matters", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/matters")>()),
  getMatter: mocks.getMatter,
  getMatterItems: mocks.getMatterItems,
}));

const MATTER = {
  id: "matter-1",
  name: "Deposit dispute",
  description: "Letters to the landlord",
  jurisdiction: "US-IN",
  status: "open",
  tags: ["housing"],
  research_query_id: null,
  created_at: "2026-10-24T14:00:00Z",
  updated_at: "2026-10-25T14:00:00Z",
};

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.matterId = "matter-1";
  mocks.getMatter.mockResolvedValue(MATTER);
  mocks.getMatterItems.mockResolvedValue([]);
});

describe("matter page", () => {
  it("shows the matter's details", async () => {
    render(<MatterPage />);

    expect(await screen.findByRole("heading", { name: "Deposit dispute" })).toBeTruthy();
    expect(screen.getByText("Open")).toBeTruthy();
    expect(screen.getByText("Indiana + federal law")).toBeTruthy();
    expect(screen.getByText("housing")).toBeTruthy();
    expect(screen.getByText("Letters to the landlord")).toBeTruthy();
    expect(screen.getByText(new Date(MATTER.updated_at).toLocaleDateString())).toBeTruthy();
    expect(screen.getByRole("link", { name: "Back to matters" }).getAttribute("href")).toBe(
      "/matters",
    );
    expect(mocks.getMatter).toHaveBeenCalledWith("test-token", "matter-1");
  });

  it("leaves out a missing description and jurisdiction", async () => {
    mocks.getMatter.mockResolvedValue({ ...MATTER, description: null, jurisdiction: null });
    render(<MatterPage />);

    await screen.findByRole("heading", { name: "Deposit dispute" });
    expect(screen.queryByText("Letters to the landlord")).toBeNull();
    expect(screen.queryByText("Indiana + federal law")).toBeNull();
  });

  it("shows Matter not found and nothing about it on a 404", async () => {
    mocks.getMatter.mockRejectedValue(new ApiError("Not found.", 404, "matter_not_found"));
    render(<MatterPage />);

    expect(await screen.findByRole("heading", { name: "Matter not found" })).toBeTruthy();
    expect(screen.queryByText("Deposit dispute")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("links to the terms when they are not accepted", async () => {
    mocks.getMatter.mockRejectedValue(
      new ApiError("Accept the terms.", 403, "terms_acceptance_required"),
    );
    render(<MatterPage />);

    const link = await screen.findByRole("link", { name: "current research terms" });
    expect(link.getAttribute("href")).toBe("/terms");
  });

  it("offers Try again after a failed load, and loads on the click", async () => {
    mocks.getMatter.mockRejectedValueOnce(new Error("The server is down."));
    render(<MatterPage />);

    expect((await screen.findByRole("alert")).textContent).toBe("The server is down.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByRole("heading", { name: "Deposit dispute" })).toBeTruthy();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("drops the last matter's details when the address changes to another", async () => {
    const { rerender } = render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    let finish: (matter: typeof MATTER) => void = () => {};
    mocks.getMatter.mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mocks.matterId = "matter-2";
    rerender(<MatterPage />);

    expect(screen.queryByText("Deposit dispute")).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Loading your matter…");

    finish({ ...MATTER, id: "matter-2", name: "Old lease" });
    expect(await screen.findByRole("heading", { name: "Old lease" })).toBeTruthy();
  });
});
