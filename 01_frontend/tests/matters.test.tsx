import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import MattersPage from "../src/app/matters/page";
import { ApiError } from "../src/lib/api";

// Tests for /matters (US-01-F, T-56). Clerk, next/link and the matter requests are mocked, so no
// server or account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getMatters: vi.fn(),
  createMatter: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/matters", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/matters")>()),
  getMatters: mocks.getMatters,
  createMatter: mocks.createMatter,
}));

const OPEN = {
  id: "matter-1",
  name: "Deposit dispute",
  description: null,
  jurisdiction: "US-IN",
  status: "open",
  tags: ["housing", "follow-up"],
  research_query_id: null,
  created_at: "2026-10-24T14:00:00Z",
  updated_at: "2026-10-25T14:00:00Z",
};

const ARCHIVED = {
  ...OPEN,
  id: "matter-2",
  name: "Old lease",
  jurisdiction: null,
  status: "archived",
  tags: [],
};

afterEach(cleanup);
beforeEach(() => {
  vi.clearAllMocks();
  mocks.getMatters.mockResolvedValue([OPEN, ARCHIVED]);
  mocks.createMatter.mockResolvedValue(OPEN);
});

function type(label: string | RegExp, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}

function save() {
  fireEvent.click(screen.getByRole("button", { name: "Save matter" }));
}

async function openForm() {
  render(<MattersPage />);
  fireEvent.click(await screen.findByRole("button", { name: "New matter" }));
}

describe("matters board", () => {
  it("shows a card with the name, status, jurisdiction, tags and last update", async () => {
    render(<MattersPage />);

    const link = await screen.findByRole("link", { name: "Deposit dispute" });
    expect(link.getAttribute("href")).toBe("/matters/matter-1");
    const card = within(link.closest("li") as HTMLElement);
    expect(card.getByText("Open")).toBeTruthy();
    expect(card.getByText("Indiana + federal law")).toBeTruthy();
    expect(card.getByText("housing")).toBeTruthy();
    expect(card.getByText("follow-up")).toBeTruthy();
    expect(card.getByText(new Date(OPEN.updated_at).toLocaleDateString())).toBeTruthy();
    expect(mocks.getMatters).toHaveBeenCalledWith("test-token");
  });

  it("lists archived matters below the open ones", async () => {
    mocks.getMatters.mockResolvedValue([ARCHIVED, OPEN]);
    render(<MattersPage />);

    const open = await screen.findByRole("region", { name: "Open" });
    const archived = screen.getByRole("region", { name: "Archived" });
    expect(within(open).getByText("Deposit dispute")).toBeTruthy();
    expect(within(archived).getByText("Old lease")).toBeTruthy();
    expect(open.compareDocumentPosition(archived) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("leaves out the group with no matters", async () => {
    mocks.getMatters.mockResolvedValue([ARCHIVED]);
    render(<MattersPage />);

    await screen.findByRole("region", { name: "Archived" });
    expect(screen.queryByRole("region", { name: "Open" })).toBeNull();
  });

  it("shows no jurisdiction badge on a matter without one", async () => {
    mocks.getMatters.mockResolvedValue([ARCHIVED]);
    render(<MattersPage />);

    await screen.findByText("Old lease");
    expect(screen.queryByText("Indiana + federal law")).toBeNull();
    expect(screen.queryByText("Federal law only")).toBeNull();
  });

  it("says what a matter is and starts one when there are no matters", async () => {
    mocks.getMatters.mockResolvedValue([]);
    render(<MattersPage />);

    expect(await screen.findByText(/A matter keeps the research answers/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Start a new matter" }));

    expect(screen.getByRole("heading", { name: "New matter" })).toBeTruthy();
    expect(screen.getByLabelText("Name")).toBeTruthy();
  });

  it("links to the terms when they are not accepted", async () => {
    mocks.getMatters.mockRejectedValue(
      new ApiError("Accept the terms.", 403, "terms_acceptance_required"),
    );
    render(<MattersPage />);

    const link = await screen.findByRole("link", { name: "current research terms" });
    expect(link.getAttribute("href")).toBe("/terms");
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("offers Try again after a failed load, and loads on the click", async () => {
    mocks.getMatters.mockRejectedValueOnce(new ApiError("The server is down.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));
    render(<MattersPage />);

    expect((await screen.findByRole("alert")).textContent).toBe("The server is down.");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));

    await screen.findByText("Deposit dispute");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(mocks.getMatters).toHaveBeenCalledTimes(2);
  });
});

describe("new matter form", () => {
  it("keeps the form closed until New matter is clicked", async () => {
    render(<MattersPage />);

    await screen.findByText("Deposit dispute");
    expect(screen.queryByLabelText("Name")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "New matter" }));
    expect(screen.getByLabelText("Name")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New matter" })).toBeNull();
  });

  it("is available on an empty board through Start a new matter", async () => {
    mocks.getMatters.mockResolvedValue([]);
    render(<MattersPage />);

    expect(await screen.findByRole("button", { name: "Start a new matter" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New matter" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Start a new matter" }));

    expect(screen.getByLabelText("Name")).toBeTruthy();
  });

  it("refuses a blank name without calling the server", async () => {
    await openForm();
    type("Name", "   ");
    save();

    expect(screen.getByRole("alert").textContent).toBe("Name is required.");
    expect(mocks.createMatter).not.toHaveBeenCalled();
  });

  it.each([
    ["Name", "x".repeat(121), "Name must be at most 120 characters."],
    [/^Description/, "x".repeat(2001), "Description must be at most 2,000 characters."],
    [/^Tags/, Array(11).fill("tag").join(","), "Tags must contain at most 10 items."],
    [/^Tags/, "x".repeat(31), "Each tag must be at most 30 characters."],
  ])("refuses over-limit input in %s", async (label, value, message) => {
    await openForm();
    type("Name", "Deposit dispute");
    type(label, value);
    save();

    expect(screen.getByRole("alert").textContent).toBe(message);
    expect(mocks.createMatter).not.toHaveBeenCalled();
  });

  it("sends only a trimmed name and the status when nothing else is filled in", async () => {
    await openForm();
    type("Name", "  Deposit dispute  ");
    type(/^Description/, "   ");
    type(/^Tags/, " , ,");
    save();

    await screen.findByRole("button", { name: "New matter" });
    expect(mocks.createMatter).toHaveBeenCalledWith("test-token", {
      name: "Deposit dispute",
      status: "open",
    });
  });

  it("sends every field, with the tags trimmed and split", async () => {
    await openForm();
    type("Name", "Deposit dispute");
    type(/^Description/, " Letters to the landlord ");
    type(/^Jurisdiction/, "US-FED");
    type("Status", "archived");
    type(/^Tags/, " housing, follow-up ,,");
    save();

    await screen.findByRole("button", { name: "New matter" });
    expect(mocks.createMatter).toHaveBeenCalledWith("test-token", {
      name: "Deposit dispute",
      description: "Letters to the landlord",
      jurisdiction: "US-FED",
      status: "archived",
      tags: ["housing", "follow-up"],
    });
  });

  it("shows the new matter on the board as soon as it is saved", async () => {
    mocks.getMatters.mockResolvedValueOnce([ARCHIVED]);
    await openForm();
    type("Name", "Deposit dispute");
    mocks.getMatters.mockResolvedValue([OPEN, ARCHIVED]);
    save();

    expect(await screen.findByRole("link", { name: "Deposit dispute" })).toBeTruthy();
    expect(screen.queryByLabelText("Name")).toBeNull();
    expect(mocks.getMatters).toHaveBeenCalledTimes(2);
  });

  it("keeps what was typed when the server refuses", async () => {
    mocks.createMatter.mockRejectedValue(new ApiError("The server is down.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));
    await openForm();
    type("Name", "Deposit dispute");
    save();

    expect((await screen.findByRole("alert")).textContent).toBe("The server is down.");
    expect((screen.getByLabelText("Name") as HTMLInputElement).value).toBe("Deposit dispute");
    expect(mocks.getMatters).toHaveBeenCalledTimes(1);
  });

  it("closes on Cancel without saving", async () => {
    await openForm();
    type("Name", "Deposit dispute");
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByLabelText("Name")).toBeNull();
    expect(mocks.createMatter).not.toHaveBeenCalled();
  });
});


it("retries creating a matter with the retained form values", async () => {
  mocks.createMatter.mockRejectedValueOnce(
    new ApiError("Temporarily unavailable.", 503, "service_unavailable", [], {
      retryable: true, requestId: "matter-retry",
    }),
  );
  await openForm();
  type("Name", "Deposit dispute");
  type(/^Description/, "Keep these details");
  type(/^Tags/, "housing, evidence");
  save();
  await screen.findByRole("alert");
  expect((screen.getByLabelText(/^Description/) as HTMLTextAreaElement).value).toBe("Keep these details");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByRole("button", { name: "New matter" });
  expect(mocks.createMatter).toHaveBeenCalledTimes(2);
  expect(mocks.createMatter.mock.calls[1]).toEqual(mocks.createMatter.mock.calls[0]);
});
