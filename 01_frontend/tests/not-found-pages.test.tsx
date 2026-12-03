import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import DocumentPage from "../src/app/documents/[documentId]/page";
import SourcePage from "../src/app/sources/[id]/page";
import { ApiError } from "../src/lib/api";

// A not-found page says it once, in its card, and keeps the Reference line users quote.
const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  getDocument: vi.fn(),
  apiRequest: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/navigation", () => ({
  useParams: () => ({ documentId: "doc-1", id: "42" }),
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams(),
}));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
vi.mock("../src/lib/clause-questions", () => ({ listClauseQuestions: async () => [], askClauseQuestion: async () => { throw new Error("Unexpected question"); } }));
vi.mock("../src/lib/settings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/settings")>()),
  getSettings: async () => ({ default_jurisdiction: null }),
}));
vi.mock("../src/lib/documents", () => ({ getDocument: mocks.getDocument, startExplanations: vi.fn(), startClassification: vi.fn(), getJob: vi.fn() }));
// Only the network call is faked; ApiError stays the real class, so the page's instanceof holds.
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

afterEach(cleanup);
beforeEach(() => {
  vi.resetAllMocks();
  mocks.getToken.mockResolvedValue("token");
});

// The card is the section that holds the page's heading.
async function card(heading: string) {
  return (await screen.findByRole("heading", { name: heading })).closest("section")!;
}

it("document page: a 404 shows the card once, with its reference inside", async () => {
  mocks.getDocument.mockRejectedValue(new ApiError(
    "Document not found. Return to your documents list.", 404, "document_not_found", [],
    { retryable: false, requestId: "req-missing" },
  ));
  render(<DocumentPage />);
  const section = await card("Document not found");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByText("Document not found. Return to your documents list.")).toBeNull();
  expect(section.textContent).toContain("Reference: document_not_found, request req-missing");
});

it("source page: a 404 shows the card once, with its reference inside", async () => {
  mocks.apiRequest.mockRejectedValue(new ApiError(
    "Source not found.", 404, "source_not_found", [], { retryable: false, requestId: "req-source" },
  ));
  render(<SourcePage />);
  const section = await card("Source not found");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(section.textContent).toContain("Reference: source_not_found, request req-source");
});

it("source page: a 422 shows the same card, not the generic field sentence", async () => {
  mocks.apiRequest.mockRejectedValue(new ApiError(
    "The submitted fields are invalid. Check them and submit again.", 422, "validation_error", [],
    { retryable: false, requestId: "req-invalid" },
  ));
  render(<SourcePage />);
  const section = await card("Source not found");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByText(/The submitted fields are invalid/)).toBeNull();
  expect(section.textContent).toContain("Reference: validation_error, request req-invalid");
});

it("document page: any other failure still shows the alert", async () => {
  mocks.getDocument.mockRejectedValue(new ApiError(
    "Something went wrong. Try again.", 500, "internal_error", [], { retryable: true, requestId: "req-500" },
  ));
  render(<DocumentPage />);
  expect((await screen.findByRole("alert")).textContent).toBe("Something went wrong. Try again.");
  expect(screen.getByText("Reference: internal_error, request req-500")).toBeTruthy();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
});
