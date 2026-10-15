import "@testing-library/jest-dom/vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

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
const DESCRIPTION =
  "My landlord kept my whole security deposit after I moved out.";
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

beforeEach(() => vi.mocked(apiRequest).mockReset());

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
    beforeEach(() => {
      vi.mocked(apiRequest).mockImplementation(async (path: string) => {
        if (path === "/terms/status") return { accepted: true };
        if (path === "/intake")
          return {
            query_id: "q1",
            jurisdiction: "US-IN",
            issue_category: "housing",
            description: DESCRIPTION,
          };
        if (path.endsWith("/extract") || path.endsWith("/facts"))
          return {
            query_id: "q1",
            facts: [{ id: "f1", text: "Deposit kept." }],
            disclaimer: "",
          };
        if (path.endsWith("/answer"))
          return {
            answer: "Notice is required [1].",
            citations: [citation],
            disclaimer: "",
          };
        throw new Error(`unexpected request: ${path}`);
      });
    });

    it("intake step: one banner", async () => {
      render(<ResearchPage />);
      await screen.findByLabelText("Jurisdiction");
      expect(banners()).toHaveLength(1);
    });

    it("answer step: one banner, inside the answer section", async () => {
      render(<ResearchPage />);
      fireEvent.change(await screen.findByLabelText("Jurisdiction"), {
        target: { value: "US-IN" },
      });
      fireEvent.change(screen.getByLabelText("Issue category"), {
        target: { value: "housing" },
      });
      fireEvent.change(screen.getByLabelText("Describe your situation"), {
        target: { value: DESCRIPTION },
      });
      fireEvent.click(
        screen.getByRole("button", { name: "Save research request" }),
      );
      await screen.findByLabelText("Fact 1");
      fireEvent.click(
        screen.getByRole("button", { name: "Confirm reviewed facts" }),
      );
      fireEvent.click(
        await screen.findByRole("button", { name: "Get cited answer" }),
      );
      const answerSection = await screen.findByRole("region", {
        name: "Answer",
      });
      expect(banners()).toHaveLength(1);
      expect(
        within(answerSection).getByTestId("disclaimer-banner"),
      ).toBeInTheDocument();
    });
  });
});
