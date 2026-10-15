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
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: vi.fn() }) }));
vi.mock("@/lib/api", () => ({ apiRequest: vi.fn() }));

import { apiRequest } from "@/lib/api";
import ResearchPage from "@/app/research/page";

const DESCRIPTION =
  "My landlord kept my whole security deposit after I moved out.";
const facts = [{ fact_id: "f1", text: "Landlord kept the security deposit." }];

afterEach(cleanup);
beforeEach(() => {
  vi.mocked(apiRequest).mockReset();
  vi.mocked(apiRequest).mockImplementation(async (path: string) => {
    if (path === "/terms/status") return { accepted: true };
    if (path === "/intake")
      return {
        query_id: "q1",
        jurisdiction: "US-IN",
        issue_category: "housing",
        description: DESCRIPTION,
      };
    // The extract and facts responses as PR #20 shapes them
    if (path === "/intake/q1/extract")
      return {
        query_id: "q1",
        status: "ready_for_review",
        facts,
        clarifying_questions: [],
        disclaimer: "",
      };
    if (path === "/intake/q1/facts")
      return {
        query_id: "q1",
        facts,
        facts_status: "confirmed",
        facts_revision: 1,
      };
    throw new Error(`unexpected request: ${path}`);
  });
});

describe("ResearchPage results link", () => {
  it("links to the search results for the request once the facts are confirmed", async () => {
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

    const link = await screen.findByRole("link", {
      name: "Search for relevant law →",
    });
    expect(link).toHaveAttribute("href", "/research/results?query_id=q1");
    expect(
      screen.queryByRole("button", { name: "Get cited answer" }),
    ).not.toBeInTheDocument();
  });
});
