import "@testing-library/jest-dom/vitest";
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    getToken: async () => "token",
    isLoaded: true,
    isSignedIn: true,
  }),
}));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "42" }) }));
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

describe("SourcePage corpus stamp", () => {
  beforeEach(() => vi.mocked(apiRequest).mockReset());

  it("shows the source name and the latest refresh date", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...source,
      corpus: { source_name: "uscode", last_refreshed: "2026-10-02T12:00:00Z" },
    });
    const { container } = render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(screen.getByText("uscode")).toBeInTheDocument();
    expect(container).toHaveTextContent("Corpus last refreshed Oct 2, 2026");
  });

  it("shows fallback text when no run is recorded", async () => {
    vi.mocked(apiRequest).mockResolvedValue({
      ...source,
      corpus: { source_name: "uscode", last_refreshed: null },
    });
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(
      screen.getByText(/Corpus refresh date not recorded/),
    ).toBeInTheDocument();
  });
});
