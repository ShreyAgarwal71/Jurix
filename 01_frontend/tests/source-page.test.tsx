import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ getToken: vi.fn(async () => "token") }));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    getToken: mocks.getToken,
    isLoaded: true,
    isSignedIn: true,
  }),
}));
vi.mock("next/navigation", () => ({
  useParams: () => ({ id: "42" }),
  useSearchParams: () => new URLSearchParams(), // no retrieval_id: the source opened directly
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, apiRequest: vi.fn() };
});

import { ApiError, apiRequest } from "@/lib/api";
import SourcePage from "@/app/sources/[id]/page";

const base = {
  id: 42,
  title: "Sales or use tax",
  citation: "4 U.S.C. § 113",
  jurisdiction: "US-FED",
  source_url: "https://example.test/usc/4/113",
  full_text: "No State shall impose a tax.",
  chunk_count: 1,
  case_law: null,
};
const statute = {
  ...base,
  source_type: "statute",
  date: "2024-07-01",
  date_kind: "effective_date",
  statute: {
    code_title: "4",
    title_name: "FLAG AND SEAL",
    section: "113",
    history: "Pub. L. 86-272",
  },
};

afterEach(cleanup);

describe("SourcePage", () => {
  // Braces on purpose: a function returned from beforeEach runs as a cleanup after each test.
  beforeEach(() => {
    vi.mocked(apiRequest).mockReset();
  });

  it("requests the source by id and shows text and statute metadata", async () => {
    vi.mocked(apiRequest).mockResolvedValue(statute);
    render(<SourcePage />);
    expect(
      await screen.findByRole("heading", { name: "Sales or use tax" }),
    ).toBeInTheDocument();
    expect(apiRequest).toHaveBeenCalledWith("/sources/42", "token");
    expect(
      screen.getByText("No State shall impose a tax."),
    ).toBeInTheDocument();
    expect(screen.getByText(/Effective 2024-07-01/)).toBeInTheDocument();
    // No passage was named, so the page looks as it did before T-135 (T-136's case "the source
    // page with and without a cited passage": its no-parameter half).
    expect(screen.queryByText("Cited passage")).toBeNull();
    expect(screen.queryByText("Passage this search matched")).toBeNull();
    expect(
      screen.getByRole("link", {
        name: "Open the full statute section at its original source",
      }),
    ).toHaveAttribute("href", base.source_url);
  });

  it("shows case-law metadata with a decision date", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...base,
      source_type: "case_law",
      jurisdiction: "IN",
      statute: null,
      date: "2021-03-05",
      date_kind: "decision_date",
      case_law: {
        court: "indctapp",
        court_name: "Indiana Court of Appeals",
        docket_number: "49A02-2001-CT-1",
      },
    });
    render(<SourcePage />);
    expect(
      await screen.findByText(/Indiana Court of Appeals/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Decided 2021-03-05/)).toBeInTheDocument();
    expect(screen.getByText(/No\. 49A02-2001-CT-1/)).toBeInTheDocument();
  });

  it("says so when a statute has no date, never implying it is in force", async () => {
    vi.mocked(apiRequest).mockResolvedValue({ ...statute, date: null });
    render(<SourcePage />);
    expect(
      await screen.findByText(/No effective date stated/),
    ).toBeInTheDocument();
  });

  it.each([
    [
      "a statute",
      { ...statute, corpus: { source_name: "United States Code", last_refreshed: "2026-10-11T15:45:31Z", current_through: null } },
      "4 U.S.C. § 113 (2026)",
    ],
    [
      "an opinion",
      {
        ...base,
        title: "Doe v. Roe",
        citation: "113 N.E.3d 611",
        source_type: "case_law",
        jurisdiction: "US-IN",
        statute: null,
        date: "2020-05-01",
        date_kind: "decision_date",
        case_law: { court: "ind", court_name: "Indiana Supreme Court", docket_number: null },
      },
      "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)",
    ],
  ])("copies %s in Bluebook form with Copy citation and says Copied (US-07-F)", async (_kind, source, bluebook) => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    vi.mocked(apiRequest).mockResolvedValue(source);
    render(<SourcePage />);

    const button = await screen.findByRole("button", { name: /^Copy citation/ });
    expect(button).toHaveTextContent("Copy citation");
    fireEvent.click(button);

    expect(await screen.findByText("Copied")).toBe(button);
    expect(writeText).toHaveBeenCalledWith(bluebook);
  });

  it("shows the not-found state on a 404", async () => {
    vi.mocked(apiRequest).mockRejectedValue(new ApiError("Not found", 404));
    render(<SourcePage />);
    expect(
      await screen.findByRole("heading", { name: "Source not found" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Back to research" }),
    ).toHaveAttribute("href", "/research");
  });

  it("shows the error message, not the 404 state, on other failures", async () => {
    vi.mocked(apiRequest).mockRejectedValue(
      new ApiError("Server exploded", 500),
    );
    render(<SourcePage />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Server exploded",
    );
    expect(screen.queryByText("Source not found")).not.toBeInTheDocument();
  });
});
