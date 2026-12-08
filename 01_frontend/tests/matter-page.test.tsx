import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MatterPage from "../src/app/matters/[matterId]/page";
import { ApiError } from "../src/lib/api";

// Tests for /matters/{id} (US-01-F, T-57). Clerk, next/link, next/navigation and the matter requests
// are mocked, so no server or account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getMatter: vi.fn(),
  getMatterItems: vi.fn(),
  updateMatter: vi.fn(),
  getNotes: vi.fn(),
  apiRequest: vi.fn(),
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
  updateMatter: mocks.updateMatter,
}));
vi.mock("../src/lib/notes", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/notes")>()),
  getNotes: mocks.getNotes,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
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
  mocks.getNotes.mockResolvedValue([]);
  mocks.updateMatter.mockImplementation(async (_token: string, id: string, changes: object) => ({
    ...MATTER,
    ...changes,
    id,
    updated_at: "2026-11-05T14:00:00Z",
  }));
  mocks.apiRequest.mockResolvedValue({
    query_id: "query-1",
    jurisdiction: "US-FED",
    issue_category: "employment",
    description: "My employer did not pay my overtime.",
  });
});

function details() {
  return within(screen.getByRole("heading", { level: 1 }).closest("section")!);
}

function type(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function saveChanges() {
  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));
}

describe("matter page", () => {
  it("shows the matter's details", async () => {
    render(<MatterPage />);

    expect(await screen.findByRole("heading", { name: "Deposit dispute" })).toBeTruthy();
    expect(details().getByText("Open")).toBeTruthy();
    expect(details().getByText("Indiana + federal law")).toBeTruthy();
    expect(details().getByText("housing")).toBeTruthy();
    expect(details().getByText("Letters to the landlord")).toBeTruthy();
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
    expect(details().queryByText("Letters to the landlord")).toBeNull();
    expect(details().queryByText("Indiana + federal law")).toBeNull();
  });

  it("shows Matter not found and nothing about it on a 404", async () => {
    mocks.getMatter.mockRejectedValue(new ApiError("Not found.", 404, "matter_not_found"));
    render(<MatterPage />);

    expect(await screen.findByRole("heading", { name: "Matter not found" })).toBeTruthy();
    expect(screen.queryByText("Deposit dispute")).toBeNull();
    expect(screen.getByRole("alert").textContent).toBe("Not found.");
    expect(screen.queryByRole("button", {name: "Try again"})).toBeNull();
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
    mocks.getMatter.mockRejectedValueOnce(new ApiError("The server is down.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));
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

describe("matter edit form", () => {
  it("fills the form with the matter's values", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("Deposit dispute");
    expect((screen.getByLabelText(/^Description/) as HTMLTextAreaElement).value).toBe(
      "Letters to the landlord",
    );
    expect((screen.getByLabelText(/^Jurisdiction/) as HTMLSelectElement).value).toBe("US-IN");
    expect((screen.getByLabelText("Status") as HTMLSelectElement).value).toBe("open");
    expect((screen.getByLabelText(/^Tags/) as HTMLInputElement).value).toBe("housing");
  });

  it("saves every field, shows Saved and the new values", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    type("Name", "  Deposit and repairs  ");
    type(/^Description/, "   ");
    type(/^Jurisdiction/, "");
    type(/^Tags/, " housing, repairs ,");
    saveChanges();

    expect((await screen.findByRole("status")).textContent).toBe("Saved");
    expect(mocks.updateMatter).toHaveBeenCalledWith("test-token", "matter-1", {
      name: "Deposit and repairs",
      description: null,
      jurisdiction: null,
      status: "open",
      tags: ["housing", "repairs"],
    });
    expect(screen.getByRole("heading", { name: "Deposit and repairs" })).toBeTruthy();
    expect(details().getByText("repairs")).toBeTruthy();
  });

  it("archives a matter", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    type("Status", "archived");
    saveChanges();

    await screen.findByRole("status");
    expect(mocks.updateMatter.mock.calls[0][2].status).toBe("archived");
    expect(details().getByText("Archived")).toBeTruthy();
  });

  it("refuses an empty name and saves nothing", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    type("Name", "   ");
    saveChanges();

    expect((await screen.findByRole("alert")).textContent).toBe("Name is required.");
    expect(mocks.updateMatter).not.toHaveBeenCalled();
  });

  it("hides Saved after another change", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });
    saveChanges();
    await screen.findByRole("status");

    type("Name", "Deposit dispute 2");

    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("shows the server's message when saving fails", async () => {
    mocks.updateMatter.mockRejectedValue(new ApiError("The server is down.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    saveChanges();

    expect((await screen.findByRole("alert")).textContent).toBe("The server is down.");
    expect(screen.queryByText("Saved")).toBeNull();
  });
});

describe("saved research request", () => {
  it("shows the request's scope and description and links to its results and answer", async () => {
    mocks.getMatter.mockResolvedValue({ ...MATTER, research_query_id: "query-1" });
    render(<MatterPage />);

    expect(await screen.findByText("My employer did not pay my overtime.")).toBeTruthy();
    expect(screen.getByText("Federal law only · Employment")).toBeTruthy();
    expect(
      screen.getByRole("link", { name: "Open this request's results and answer" }).getAttribute("href"),
    ).toBe("/research/results?query_id=query-1");
    expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-1", "test-token");
  });

  it("is left out for a matter not saved from a request", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    expect(screen.queryByRole("heading", { name: "Saved research request" })).toBeNull();
    expect(mocks.apiRequest).not.toHaveBeenCalled();
  });
});

describe("Copy all sources on the matter page", () => {
  const item = (item_type: "statute" | "document") => ({
    id: `item-${item_type}`,
    matter_id: "matter-1",
    item_type,
    item_id: "6242",
    added_at: "2026-10-25T14:00:00Z",
    title: "Remittance of full deposit",
    citation: "Ind. Code § 32-31-3-15",
    href: "/sources/6242",
  });

  it("shows a disabled No sources to copy on an empty matter", async () => {
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    const button = await details().findByRole("button", { name: "No sources to copy" });
    expect((button as HTMLButtonElement).disabled).toBe(true);
    expect(details().queryByRole("button", { name: "Copy all sources" })).toBeNull();
  });

  it("shows No sources to copy for a matter that holds only documents", async () => {
    mocks.getMatterItems.mockResolvedValue([item("document")]);
    render(<MatterPage />);
    await screen.findByRole("heading", { name: "Deposit dispute" });

    expect(await details().findByRole("button", { name: "No sources to copy" })).toBeTruthy();
  });

  it("offers Copy all sources for a matter with a saved source", async () => {
    mocks.getMatterItems.mockResolvedValue([item("statute")]);
    render(<MatterPage />);
    await screen.findByRole("link", { name: "Remittance of full deposit" });

    const button = details().getByRole("button", { name: "Copy all sources" });
    expect((button as HTMLButtonElement).disabled).toBe(false);
  });
});
