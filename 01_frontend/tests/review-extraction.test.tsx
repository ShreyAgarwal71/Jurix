import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import ReviewPage from "../src/app/research/review/[queryId]/page";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(),
  api: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    userId: "owner",
    getToken: mocks.getToken,
  }),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useParams: () => ({ queryId: "q1" }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.api,
}));

const saved = {
  query_id: "q1",
  description: "I moved out six weeks ago and my landlord kept my deposit.",
  jurisdiction: "US-IN",
  clarifying_questions: [],
};

afterEach(cleanup);

beforeEach(() => {
  mocks.getToken.mockReset();
  mocks.getToken.mockResolvedValue("token");
  mocks.api.mockReset();
});

it("pulls the facts again when a request's facts were never extracted", async () => {
  mocks.api.mockImplementation(async (path) => {
    if (path === "/intake/q1") {
      return { ...saved, facts_status: "not_extracted", facts: [] };
    }
    if (path === "/intake/q1/extract") {
      return {
        facts: [{ fact_id: "move-out", text: "Moved out six weeks ago." }],
        clarifying_questions: [],
      };
    }
    throw new Error(`unexpected request: ${path}`);
  });

  render(<ReviewPage />);

  expect(await screen.findByLabelText("Fact 1")).toHaveValue(
    "Moved out six weeks ago.",
  );
  expect(mocks.api).toHaveBeenCalledWith("/intake/q1/extract", "token", {
    method: "POST",
  });
});

it("does not extract again when the facts are already there", async () => {
  mocks.api.mockImplementation(async (path) => {
    if (path === "/intake/q1") {
      return {
        ...saved,
        facts_status: "ready_for_review",
        facts: [{ fact_id: "move-out", text: "Moved out six weeks ago." }],
      };
    }
    throw new Error(`unexpected request: ${path}`);
  });

  render(<ReviewPage />);

  expect(await screen.findByLabelText("Fact 1")).toHaveValue(
    "Moved out six weeks ago.",
  );
  expect(
    mocks.api.mock.calls.some(([path]) => path === "/intake/q1/extract"),
  ).toBe(false);
});
