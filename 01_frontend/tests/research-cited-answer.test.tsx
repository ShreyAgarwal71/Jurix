import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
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
const facts = [{ id: "f1", text: "Landlord kept the security deposit." }];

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
    if (path === "/intake/q1/extract" || path === "/intake/q1/facts")
      return { query_id: "q1", facts, disclaimer: "" };
    if (path === "/intake/q1/answer") {
      return {
        answer:
          "A landlord must return the deposit within 45 days [1], and may deduct damages [2].",
        citations: [
          {
            marker: 1,
            source_id: 101,
            citation: "Ind. Code § 32-31-3-12",
            title: "Return of deposit",
            excerpt: "Within 45 days after termination...",
          },
          {
            marker: 2,
            source_id: 205,
            citation: "123 N.E.3d 456",
            title: "Smith v. Jones",
            excerpt: "Deductions are limited to...",
          },
        ],
        disclaimer: "Research, not legal advice.",
      };
    }
    throw new Error(`unexpected request: ${path}`);
  });
});

describe("ResearchPage cited answer", () => {
  it("links citation markers and quote blocks to the source view by real source id", async () => {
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

    const marker1 = await screen.findByRole("link", {
      name: "Source 1: Ind. Code § 32-31-3-12",
    });
    expect(marker1).toHaveAttribute("href", "/sources/101");
    expect(
      screen.getByRole("link", { name: "Source 2: 123 N.E.3d 456" }),
    ).toHaveAttribute("href", "/sources/205");

    const fullTextLinks = screen.getAllByRole("link", {
      name: "View full text",
    });
    expect(fullTextLinks.map((l) => l.getAttribute("href"))).toEqual([
      "/sources/101",
      "/sources/205",
    ]);

    expect(screen.getByText(/AI-generated summary/)).toBeInTheDocument();
    expect(screen.getAllByText(/not AI-generated/i)).toHaveLength(2);
    expect(apiRequest).toHaveBeenCalledWith("/intake/q1/answer", "token", {
      method: "POST",
    });
  });

  it("shows an error and keeps the facts if answering fails", async () => {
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

    const base = vi.mocked(apiRequest).getMockImplementation()!;
    vi.mocked(apiRequest).mockImplementation(
      async (path: string, ...rest: unknown[]) => {
        if (path === "/intake/q1/answer")
          throw new Error("Answering is unavailable.");
        return (base as (p: string, ...r: unknown[]) => Promise<unknown>)(
          path,
          ...rest,
        );
      },
    );
    fireEvent.click(
      await screen.findByRole("button", { name: "Get cited answer" }),
    );

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(
        "Answering is unavailable.",
      ),
    );
    expect(screen.getByLabelText("Fact 1")).toBeInTheDocument();
  });
});
