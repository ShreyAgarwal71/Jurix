import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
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

import { apiRequest } from "@/lib/api";
import SourcePage from "@/app/sources/[id]/page";

const source = {
  id: 42,
  source_type: "statute",
  title: "Sales or use tax",
  citation: "4 U.S.C. § 113",
  jurisdiction: "US-FED",
  source_url: "https://example.test/usc/4/113",
  full_text: "No State shall impose a tax.",
  chunk_count: 1,
  case_law: null,
  date: "2024-07-01",
  date_kind: "effective_date",
  statute: {
    code_title: "4",
    title_name: "FLAG AND SEAL",
    section: "113",
    history: "",
  },
};

const REFRESHED = "2026-10-02T12:00:00Z";
// The time shown depends on the machine's time zone and locale, so the
// expected text comes from the same call the component makes. Its spaces are
// made plain, as toHaveTextContent does with the page text, since some Node
// versions put a narrow no-break space before AM/PM.
const shown = new Date(REFRESHED)
  .toLocaleString(undefined, { timeZoneName: "short" })
  .replace(/\s+/g, " ");

afterEach(cleanup);

describe("SourcePage corpus stamp", () => {
  // Braces on purpose: a function returned from beforeEach runs as a cleanup after each test.
  beforeEach(() => {
    vi.mocked(apiRequest).mockReset();
  });

  it("shows the source name and the latest refresh date", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...source,
      corpus: { source_name: "uscode", last_refreshed: REFRESHED },
    });
    const { container } = render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(container).toHaveTextContent(`Corpus last refreshed on ${shown}`);
    const time = container.querySelector("time");
    expect(time).toHaveAttribute("datetime", REFRESHED);
  });

  it("shows what the source's text is current through", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...source,
      corpus: {
        source_name: "uscode",
        last_refreshed: REFRESHED,
        current_through: "release point 119-138 (November 3, 2026)",
      },
    });
    const { container } = render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(container).toHaveTextContent(
      `Corpus last refreshed on ${shown} · Current through release point 119-138 (November 3, 2026)`,
    );
  });

  it("shows fallback text when no run is recorded", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...source,
      corpus: { source_name: "uscode", last_refreshed: null },
    });
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(
      screen.getByText(/Refresh date unavailable/),
    ).toBeInTheDocument();
  });
});
