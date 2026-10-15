import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/app/components/disclaimer-banner", async () => {
  const React = await import("react");
  return {
    DisclaimerBanner: () =>
      React.createElement("div", { "data-testid": "disclaimer-banner" }),
  };
});
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    getToken: async () => "token",
    isLoaded: true,
    isSignedIn: true,
  }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn() }),
  useParams: () => ({ id: "42" }),
  useSearchParams: () => new URLSearchParams(), // no retrieval_id: the source opened directly
}));
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return { ...actual, apiRequest: vi.fn() };
});

import { ApiError, apiRequest } from "@/lib/api";
import { CitedAnswer } from "@/app/components/cited-answer";
import ResearchPage from "@/app/research/page";
import SourcePage from "@/app/sources/[id]/page";

const banners = () => screen.queryAllByTestId("disclaimer-banner");
const citation = {
  marker: 1,
  source_id: 101,
  citation: "c",
  title: "t",
  excerpt: "e",
};
const source = {
  id: 42,
  source_type: "statute",
  title: "Sales or use tax",
  citation: "4 U.S.C. § 113",
  jurisdiction: "US-FED",
  source_url: "https://example.test/x",
  full_text: "Text.",
  chunk_count: 1,
  case_law: null,
  date: null,
  date_kind: "effective_date",
  statute: { code_title: "4", title_name: "FLAG", section: "113", history: "" },
  corpus: { source_name: "uscode", last_refreshed: null },
};

afterEach(cleanup);
// Braces on purpose: a function returned from beforeEach runs as a cleanup after each test.
beforeEach(() => {
  vi.mocked(apiRequest).mockReset();
});

describe("disclaimer banner on every covered view", () => {
  it("source view: present when loaded", async () => {
    vi.mocked(apiRequest).mockResolvedValue(source);
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Sales or use tax" });
    expect(banners()).toHaveLength(1);
  });

  it("source view: present in the 404 state", async () => {
    vi.mocked(apiRequest).mockRejectedValue(new ApiError("Not found", 404));
    render(<SourcePage />);
    await screen.findByRole("heading", { name: "Source not found" });
    expect(banners()).toHaveLength(1);
  });

  it("results/answer component: exactly one banner, before the AI text", () => {
    render(
      <CitedAnswer answer="Notice is required [1]." citations={[citation]} />,
    );
    expect(banners()).toHaveLength(1);
    const follows = banners()[0].compareDocumentPosition(
      screen.getByText(/Notice is required/),
    );
    expect(follows & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  describe("research page", () => {
    // On load the page makes one request, the terms check; accepted terms show the form.
    beforeEach(() => {
      vi.mocked(apiRequest).mockImplementation(async (path: string) => {
        if (path === "/terms/status") return { accepted: true };
        throw new Error(`unexpected request: ${path}`);
      });
    });

    it("intake step: one banner", async () => {
      render(<ResearchPage />);
      await screen.findByLabelText("Jurisdiction");
      expect(banners()).toHaveLength(1);
    });
  });
});
