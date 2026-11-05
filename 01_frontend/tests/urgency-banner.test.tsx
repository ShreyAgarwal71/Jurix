import { act } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { UrgencyBanner, SavedUrgencyBanner } from "../src/app/components/urgency-banner";
import { LegalAidContacts } from "../src/app/components/legal-aid-contacts";
import ResearchPage from "../src/app/research/page";
import AnswerPage from "../src/app/research/answer/page";
import { ApiError } from "../src/lib/api";
import type { IntakeUrgency, Urgency } from "../src/lib/urgency";

const mocks = vi.hoisted(() => ({
  apiRequest: vi.fn(),
  getToken: vi.fn<() => Promise<string | null>>(),
  router: { push: vi.fn(), replace: vi.fn() },
}));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ isLoaded: true, isSignedIn: true, userId: "owner", getToken: mocks.getToken }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => mocks.router,
  useSearchParams: () => new URLSearchParams("retrieval_id=ret-1"),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a>,
}));
vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));

const flagged: Urgency = {
  flags: [
    { kind: "deadline", evidence: "respond by Friday", detected_by: "phrase_fallback" },
    { kind: "court_date", evidence: "court date", detected_by: "model" },
    { kind: "eviction_notice", evidence: "eviction notice", detected_by: "phrase_fallback" },
  ],
  dismissed: false,
};
let saved: IntakeUrgency;

function directory(jurisdiction: string) {
  return {
    jurisdiction,
    organizations: [{
      organization_id: jurisdiction,
      name: jurisdiction === "US-IN" ? "Indiana fixture" : "National fixture",
      jurisdiction,
      phone: jurisdiction === "US-IN" ? "555-0100" : null,
      website: "https://example.com/help",
      notes: "Synthetic directory fixture.",
    }],
    disclaimer: "Research, not legal advice.",
  };
}

beforeEach(() => {
  vi.resetAllMocks();
  saved = { query_id: "query-1", jurisdiction: "US-IN", urgency: structuredClone(flagged) };
  mocks.getToken.mockResolvedValue("token");
  mocks.apiRequest.mockImplementation(async (path: string, _token: string, options?: RequestInit) => {
    if (path.startsWith("/legal-aid?")) return directory(new URLSearchParams(path.split("?")[1]).get("jurisdiction")!);
    if (path === "/intake/query-1/urgency") {
      saved = { ...saved, urgency: { ...saved.urgency, ...JSON.parse(String(options?.body)) } };
      return { query_id: saved.query_id, urgency: saved.urgency };
    }
    if (path === "/intake/query-1") return saved;
    if (path === "/terms/status") return { accepted: true };
    if (path === "/users/me") return { default_jurisdiction: null };
    if (path === "/intake") return { query_id: "query-1", ...JSON.parse(String(options?.body)) };
    if (path === "/intake/query-1/extract") return {
      query_id: "query-1", status: "ready_for_review", facts: [{ fact_id: "f1", text: "Reported situation." }],
      clarifying_questions: [], urgency: saved.urgency,
    };
    if (path === "/research/generate") return {
      answer_id: "answer-1", query_id: "query-1", retrieval_id: "ret-1", status: "insufficient_support",
      sentences: [], word_count: 0, message: "No supported answer.", validation_version: "legacy",
    };
    throw new Error(`Unexpected API request: ${path}`);
  });
});
afterEach(cleanup);

it("shows every reason and exact evidence with Indiana contacts", async () => {
  const { container } = render(<UrgencyBanner queryId="query-1" jurisdiction="US-IN" urgency={flagged} onChanged={vi.fn()} />);
  expect(screen.getByText("Possible deadline:")).toBeTruthy();
  expect(screen.getByText("Possible court date or hearing:")).toBeTruthy();
  expect(screen.getByText("Possible eviction notice:")).toBeTruthy();
  expect(Array.from(container.querySelectorAll("q"), (node) => node.textContent)).toEqual(flagged.flags.map((flag) => flag.evidence));
  const link = await screen.findByRole("link", { name: /Indiana fixture/ });
  expect(link.getAttribute("href")).toBe("https://example.com/help");
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(screen.getByRole("link", { name: "555-0100" }).getAttribute("href")).toBe("tel:555-0100");
  expect(mocks.apiRequest).toHaveBeenCalledWith("/legal-aid?jurisdiction=US-IN", "token");
});

it("loads national resources without inventing a phone number", async () => {
  render(<UrgencyBanner queryId="query-1" jurisdiction="US-FED" urgency={flagged} onChanged={vi.fn()} />);
  await screen.findByRole("link", { name: /National fixture/ });
  expect(screen.queryByText(/Phone:/)).toBeNull();
  expect(screen.queryByRole("link", { name: /Indiana fixture/ })).toBeNull();
});

it.each([{ flags: [], dismissed: false }, { ...flagged, dismissed: true }])("hides nonurgent or dismissed notices without requesting contacts", (urgency) => {
  render(<UrgencyBanner queryId="query-1" jurisdiction="US-IN" urgency={urgency} onChanged={vi.fn()} />);
  expect(screen.queryByRole("complementary", { name: "Urgency notice" })).toBeNull();
  expect(mocks.apiRequest).not.toHaveBeenCalled();
});

it("keeps the warning visible on directory failure and retries contacts", async () => {
  mocks.apiRequest.mockRejectedValueOnce(new Error("Contacts unavailable"));
  render(<UrgencyBanner queryId="query-1" jurisdiction="US-IN" urgency={flagged} onChanged={vi.fn()} />);
  await screen.findByText("Contacts unavailable");
  expect(screen.getByText("Possible deadline:")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Retry loading contacts" }));
  await screen.findByRole("link", { name: /Indiana fixture/ });
  expect(screen.queryByText("Contacts unavailable")).toBeNull();
});

it("keeps the urgency recommendation when the directory is empty", async () => {
  mocks.apiRequest.mockResolvedValueOnce({ ...directory("US-IN"), organizations: [] });
  render(<UrgencyBanner queryId="query-1" jurisdiction="US-IN" urgency={flagged} onChanged={vi.fn()} />);
  await screen.findByText(/No resources are currently listed/);
  expect(screen.getByText(/Consider contacting a licensed attorney promptly/)).toBeTruthy();
});

it("saves dismissal and respects it when the saved banner is reopened", async () => {
  const view = render(<SavedUrgencyBanner queryId="query-1" />);
  fireEvent.click(await screen.findByRole("button", { name: "Dismiss notice" }));
  await waitFor(() => expect(screen.queryByRole("complementary", { name: "Urgency notice" })).toBeNull());
  expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-1/urgency", "token", {
    method: "PATCH", body: JSON.stringify({ dismissed: true }),
  });
  expect(saved.urgency.flags).toEqual(flagged.flags);
  view.unmount();
  const reopened = render(<SavedUrgencyBanner queryId="query-1" />);
  await waitFor(() => expect(reopened.container.textContent).toBe(""));
});

it("keeps the notice visible when saving dismissal fails", async () => {
  const onChanged = vi.fn();
  render(<UrgencyBanner queryId="query-1" jurisdiction="US-IN" urgency={flagged} onChanged={onChanged} />);
  await screen.findByRole("link", { name: /Indiana fixture/ });
  mocks.apiRequest.mockRejectedValueOnce(new Error("Dismissal not saved"));
  fireEvent.click(screen.getByRole("button", { name: "Dismiss notice" }));
  await screen.findByText("Dismissal not saved");
  expect(screen.getByRole("complementary", { name: "Urgency notice" })).toBeTruthy();
  expect(onChanged).not.toHaveBeenCalled();
  expect((screen.getByRole("button", { name: "Dismiss notice" }) as HTMLButtonElement).disabled).toBe(false);
});

it("retries a failed saved-request lookup", async () => {
  mocks.apiRequest.mockRejectedValueOnce(new Error("Request unavailable"));
  render(<SavedUrgencyBanner queryId="query-1" />);
  await screen.findByText("Request unavailable");
  fireEvent.click(screen.getByRole("button", { name: "Retry loading urgency notice" }));
  await screen.findByRole("complementary", { name: "Urgency notice" });
});

it("shows no notice and keeps the page when the saved request has no urgency", async () => {
  mocks.apiRequest.mockResolvedValueOnce({ query_id: "query-1", jurisdiction: "US-IN" });
  const view = render(<main><h1>Answer</h1><SavedUrgencyBanner queryId="query-1" /></main>);
  // Once loaded, only the heading is left. A crash would have unmounted the heading too.
  await waitFor(() => expect(view.container.textContent).toBe("Answer"));
  expect(screen.queryByRole("complementary", { name: "Urgency notice" })).toBeNull();
  expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-1", "token");
});

it("renders nothing when the saved request is not found", async () => {
  mocks.apiRequest.mockRejectedValueOnce(new ApiError("Research request not found.", 404, "query_not_found"));
  const view = render(<SavedUrgencyBanner queryId="query-1" />);
  await waitFor(() => expect(view.container.innerHTML).toBe(""));
  expect(screen.queryByRole("alert")).toBeNull();
  expect(screen.queryByRole("button", { name: "Retry loading urgency notice" })).toBeNull();
});

it("ignores an older directory response after jurisdiction changes", async () => {
  let resolveOld!: (value: ReturnType<typeof directory>) => void;
  mocks.apiRequest.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve; }));
  const view = render(<LegalAidContacts jurisdiction="US-IN" />);
  await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledTimes(1));
  view.rerender(<LegalAidContacts jurisdiction="US-FED" />);
  await screen.findByRole("link", { name: /National fixture/ });
  await act(async () => resolveOld(directory("US-IN")));
  expect(screen.queryByRole("link", { name: /Indiana fixture/ })).toBeNull();
});

it("shows extraction urgency on the facts page and honors dismissal on the answer page", async () => {
  const facts = render(<ResearchPage />);
  fireEvent.change(await screen.findByLabelText("Jurisdiction"), { target: { value: "US-IN" } });
  fireEvent.change(screen.getByLabelText("Issue category"), { target: { value: "housing" } });
  fireEvent.change(screen.getByLabelText("Describe your situation"), { target: { value: "My court date is tomorrow and I must respond by Friday." } });
  fireEvent.click(screen.getByRole("button", { name: "Save research request" }));
  fireEvent.click(await screen.findByRole("button", { name: "Dismiss notice" }));
  await waitFor(() => expect(saved.urgency.dismissed).toBe(true));
  facts.unmount();
  render(<AnswerPage />);
  await screen.findByRole("heading", { name: "Jurix cannot answer this yet" });
  await waitFor(() => expect(mocks.apiRequest).toHaveBeenCalledWith("/intake/query-1", "token"));
  expect(screen.queryByRole("complementary", { name: "Urgency notice" })).toBeNull();
});

it("shows urgency alongside an insufficient-support answer", async () => {
  render(<AnswerPage />);
  await screen.findByRole("heading", { name: "Jurix cannot answer this yet" });
  await screen.findByRole("complementary", { name: "Urgency notice" });
  await screen.findByRole("link", { name: /Indiana fixture/ });
});
