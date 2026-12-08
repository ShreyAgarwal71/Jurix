import { act } from "react";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import DocumentPage from "../src/app/documents/[documentId]/page";
import { ClauseList, NOT_STARTED, POLL_MS } from "../src/app/documents/[documentId]/explanations";
import { currentJob } from "../src/app/documents/[documentId]/current-job";
import type { DocumentDetail, JobEnvelope } from "../src/lib/documents";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  getDocument: vi.fn(), startExplanations: vi.fn(), getJob: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ documentId: "doc-1" }), useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
// The document page's clause questions (T-128) and the Settings default it reads: no real request.
vi.mock("../src/lib/clause-questions", () => ({ listClauseQuestions: async () => [], askClauseQuestion: async () => { throw new Error("Unexpected question"); } }));
vi.mock("../src/lib/settings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/settings")>()),
  getSettings: async () => ({ default_jurisdiction: null }),
}));
// Every API call is a mock; isJobEnvelope stays the module's own, since the page uses it to tell
// a started job from a document.
vi.mock("../src/lib/documents", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/documents")>()),
  getDocuments: vi.fn(), getDocument: mocks.getDocument, pasteDocument: vi.fn(), uploadDocument: vi.fn(),
  startExplanations: mocks.startExplanations, getJob: mocks.getJob,
}));

const rent = "1. Rent\nThe tenant pays $900 on the first day of each month.\n\n";
const deposit = "2. Deposit\nThe landlord holds a $900 security deposit.";
const clause = (position: number, heading: string, text: string, start_char: number) => ({
  clause_id: `c${position}`, position, heading, text, start_char, end_char: start_char + text.length,
  heading_path: [], section_position: null, is_continuation: false, explanation: null,
});
const detail: DocumentDetail = {
  document_id: "doc-1", title: "Lease", kind: "paste", format: "text", file_name: null,
  size_bytes: null, character_count: rent.length + deposit.length, status: "ready", clause_count: 2,
  created_at: "2026-10-30T12:00:00Z", updated_at: "2026-10-30T12:00:00Z", disclaimer: "Research, not legal advice.",
  text: rent + deposit,
  clauses: [clause(1, "1. Rent", rent, 0), clause(2, "2. Deposit", deposit, rent.length)],
  explanation_progress: { status: "not_started", explained: 0, total: 2, job_id: null },
};
const explanation = (text: string, word_count: number) => ({
  text, word_count, advice_check: "not_flagged" as const, created_at: "2026-11-01T12:00:00Z",
});
const rentExplanation = explanation("The tenant owes $900 in rent on the first day of every month.", 13);
const depositExplanation = explanation("The landlord keeps a $900 security deposit.", 7);
const explained: DocumentDetail = {
  ...detail,
  clauses: [{ ...detail.clauses[0], explanation: rentExplanation }, { ...detail.clauses[1], explanation: depositExplanation }],
  explanation_progress: { status: "completed", explained: 2, total: 2, job_id: "job-1" },
};
const envelope = (
  status: JobEnvelope["status"], completed: number, wait_seconds = 0, error: JobEnvelope["error"] = null,
): JobEnvelope => ({
  job_id: "job-1", operation: "explain_document", resource_id: "doc-1", status, wait_seconds,
  progress: { completed, total: 2, unit: "clauses" },
  result: status === "completed" ? { kind: "document", document_id: "doc-1" } : null,
  error, created_at: "2026-11-01T12:00:00Z", updated_at: "2026-11-01T12:00:00Z", disclaimer: "Research, not legal advice.",
});
const label = "Plain-language explanation (AI-written)";
const progressLine = /^Explained \d+ of \d+ clauses$/;

// The clause with this number, to look inside it alone.
const clauseCard = (position: number) =>
  within(screen.getByRole("heading", { name: `Clause ${position}` }).closest("article")!);

// Fires the next poll; the test's first line must have called vi.useFakeTimers.
const nextPoll = () => act(async () => { await vi.advanceTimersByTimeAsync(POLL_MS); });

it("toggles between one clause list and the exact full text while keeping explanation controls", () => {
  const { container } = render(<ClauseList document={explained} progress={explained.explanation_progress!} onChanged={vi.fn()} />);
  expect(container.querySelectorAll("article")).toHaveLength(2);
  fireEvent.click(screen.getByRole("button", { name: "Full text" }));
  expect(container.querySelector("#document-content")?.textContent).toBe(detail.text);
  expect(container.querySelectorAll("article")).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Show clauses" }).getAttribute("aria-pressed")).toBe("true");
  fireEvent.click(screen.getByRole("button", { name: "Show clauses" }));
  expect(container.querySelectorAll("article")).toHaveLength(2);
  expect(screen.getAllByText(label)).toHaveLength(2);
});

it("collapses only clauses over 1500 code points and expands them independently", () => {
  const boundary = "🏠".repeat(1500);
  const long = boundary + "END";
  const document = { ...detail, clauses: [
    clause(1, "", boundary, 0), clause(2, "", long, 1500), clause(3, "", long, 3003),
  ] };
  const { container } = render(<ClauseList document={document} progress={NOT_STARTED} onChanged={vi.fn()} />);
  const cards = container.querySelectorAll("article");
  expect(within(cards[0]).queryByRole("button", { name: "Show more" })).toBeNull();
  expect(cards[1].textContent).not.toContain("END");
  fireEvent.click(within(cards[1]).getByRole("button", { name: "Show more" }));
  expect(cards[1].textContent).toContain(long);
  expect(cards[2].textContent).not.toContain("END");
  expect(within(cards[1]).getByRole("button", { name: "Show less" }).getAttribute("aria-expanded")).toBe("true");
  fireEvent.click(within(cards[1]).getByRole("button", { name: "Show less" }));
  expect(cards[1].textContent).not.toContain("END");
});

it("highlights the saved Unicode range, preserves all text, and scrolls and focuses the selection", () => {
  const scroll = vi.fn();
  Object.defineProperty(HTMLElement.prototype, "scrollIntoView", { configurable: true, value: scroll });
  try {
    const prefix = "🏠 First section.\n\n";
    const selected = "Second 🏠 section.";
    const text = prefix + selected + "\nTrailing text.";
    const start = Array.from(prefix).length;
    const document = { ...detail, text, clauses: [{ ...detail.clauses[1], start_char: start, end_char: start + Array.from(selected).length }] };
    const { container } = render(<ClauseList document={document} progress={NOT_STARTED} onChanged={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: "Clause 2" }));
    const mark = container.querySelector("mark");
    expect(mark?.textContent).toBe(selected);
    expect(container.querySelector("#document-content")?.textContent).toBe(text);
    expect(scroll).toHaveBeenCalledWith({ block: "center" });
    expect(globalThis.document.activeElement).toBe(mark);
  } finally {
    Reflect.deleteProperty(HTMLElement.prototype, "scrollIntoView");
  }
});

it("shows full text without highlighting when a saved range is invalid", () => {
  const document = { ...detail, clauses: [{ ...detail.clauses[0], end_char: 999999 }] };
  const { container } = render(<ClauseList document={document} progress={NOT_STARTED} onChanged={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Clause 1" }));
  expect(container.querySelector("mark")).toBeNull();
  expect(container.querySelector("#document-content")?.textContent).toBe(detail.text);
});

afterEach(cleanup);
afterEach(() => vi.useRealTimers());
beforeEach(() => {
  vi.resetAllMocks();
  mocks.getToken.mockResolvedValue("token");
  mocks.getDocument.mockResolvedValue(detail);
});

it("lists the clauses under the Explain clauses button before any start", async () => {
  render(<DocumentPage />);
  expect(await screen.findByRole("heading", { name: "Clauses (2)" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Clause 1" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Clause 2" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Explain clauses" })).toBeTruthy();
  expect(screen.queryByText("Not explained yet")).toBeNull();
});

it("starts a job and shows its progress line while the button is disabled", async () => {
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0));
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Explain clauses" }));
  expect(await screen.findByText("Explained 0 of 2 clauses")).toBeTruthy();
  expect(mocks.startExplanations).toHaveBeenCalledWith("token", "doc-1");
  expect(screen.getByRole("button", { name: "Explain clauses" }).getAttribute("disabled")).not.toBeNull();
});

it("re-fetches the document when the job completes and shows each explanation under its clause", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0));
  mocks.getJob.mockResolvedValue(envelope("completed", 2));
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Explain clauses" }));
  await screen.findByText("Explained 0 of 2 clauses");
  mocks.getDocument.mockResolvedValue(explained);
  await nextPoll();
  expect(await screen.findAllByText(label)).toHaveLength(2);
  expect(mocks.getJob).toHaveBeenCalledWith("token", "job-1");
  // Read on load, after the start and after the job ends.
  expect(mocks.getDocument).toHaveBeenCalledTimes(3);
  for (const [position, { text, word_count }] of [[1, rentExplanation], [2, depositExplanation]] as const) {
    const card = clauseCard(position);
    expect(card.getByText(label)).toBeTruthy();
    expect(card.getByText(text)).toBeTruthy();
    expect(card.getByText(`${word_count} words`)).toBeTruthy();
    expect(card.getByText("✓ Advice check: not flagged")).toBeTruthy();
  }
  expect(screen.queryByText(progressLine)).toBeNull();
  expect(screen.queryByRole("button", { name: /explain/i })).toBeNull();
});

it("shows a failed job's message, Not explained yet under the clause left and Continue explaining", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const message = "The explanations could not be read. Try again.";
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0));
  mocks.getJob.mockResolvedValue(envelope("failed", 1, 0, { code: "explanation_invalid_output", message, retryable: true }));
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Explain clauses" }));
  await screen.findByText("Explained 0 of 2 clauses");
  mocks.getDocument.mockResolvedValue({
    ...detail,
    clauses: [{ ...detail.clauses[0], explanation: rentExplanation }, detail.clauses[1]],
    explanation_progress: { status: "failed", explained: 1, total: 2, job_id: "job-1" },
  });
  await nextPoll();
  const button = await screen.findByRole("button", { name: "Continue explaining" });
  expect(button.getAttribute("disabled")).toBeNull();
  expect(screen.getByText(message).getAttribute("role")).toBe("alert");
  expect(clauseCard(1).getByText(label)).toBeTruthy();
  expect(clauseCard(1).queryByText("Not explained yet")).toBeNull();
  expect(clauseCard(2).getByText("Not explained yet")).toBeTruthy();
  // Read on load, after the start and after the job ends.
  expect(mocks.getDocument).toHaveBeenCalledTimes(3);
});

it("shows stored explanations right away, with no progress line and no button", async () => {
  mocks.getDocument.mockResolvedValue(explained);
  render(<DocumentPage />);
  expect(await screen.findAllByText(label)).toHaveLength(2);
  expect(clauseCard(1).getByText("13 words")).toBeTruthy();
  expect(clauseCard(2).getByText("7 words")).toBeTruthy();
  expect(screen.queryByText(progressLine)).toBeNull();
  expect(screen.queryByRole("button", { name: /explain/i })).toBeNull();
});

it("follows a job that is already running when the page opens, without a click, poll after poll", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  mocks.getDocument.mockResolvedValue({ ...detail, explanation_progress: { status: "running", explained: 0, total: 2, job_id: "job-9" } });
  mocks.getJob.mockResolvedValue({ ...envelope("running", 1), job_id: "job-9" });
  render(<DocumentPage />);
  expect(await screen.findByText("Explained 0 of 2 clauses")).toBeTruthy();
  await nextPoll();
  expect(mocks.getJob).toHaveBeenCalledWith("token", "job-9");
  expect(await screen.findByText("Explained 1 of 2 clauses")).toBeTruthy();
  await nextPoll();
  expect(mocks.getJob).toHaveBeenCalledTimes(2);
  expect(mocks.startExplanations).not.toHaveBeenCalled();
});

it("says how long the wait for the shared AI service is", async () => {
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0, 12));
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Explain clauses" }));
  expect(await screen.findByText("Waiting for the shared AI service — about 12 seconds")).toBeTruthy();
});

it("re-fetches the document when the start finds every clause explained", async () => {
  mocks.startExplanations.mockResolvedValue(explained);
  render(<DocumentPage />);
  const button = await screen.findByRole("button", { name: "Explain clauses" });
  mocks.getDocument.mockResolvedValue(explained);
  fireEvent.click(button);
  expect(await screen.findAllByText(label)).toHaveLength(2);
  expect(mocks.getDocument).toHaveBeenCalledTimes(2);
  expect(screen.queryByText(progressLine)).toBeNull();
  expect(screen.queryByText(/Waiting for the shared AI service/)).toBeNull();
  expect(mocks.getJob).not.toHaveBeenCalled();
});

it("shows a rejected start's message and enables the button again", async () => {
  mocks.startExplanations.mockRejectedValue(new Error("Connection lost"));
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Explain clauses" }));
  expect((await screen.findByText("Connection lost")).getAttribute("role")).toBe("alert");
  expect(screen.getByRole("button", { name: "Explain clauses" }).getAttribute("disabled")).toBeNull();
});

it("stops following after a failed poll, and a click follows the job again", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const running = { ...envelope("running", 1), job_id: "job-9" };
  mocks.getDocument.mockResolvedValue({ ...detail, explanation_progress: { status: "running", explained: 0, total: 2, job_id: "job-9" } });
  mocks.getJob.mockResolvedValue(running).mockRejectedValueOnce(new Error("Connection lost"));
  mocks.startExplanations.mockResolvedValue(running);
  render(<DocumentPage />);
  expect(await screen.findByText("Explained 0 of 2 clauses")).toBeTruthy();
  await nextPoll();
  expect((await screen.findByText("Connection lost")).getAttribute("role")).toBe("alert");
  expect(screen.queryByText(progressLine)).toBeNull();
  const button = screen.getByRole("button", { name: "Explain clauses" });
  expect(button.getAttribute("disabled")).toBeNull();
  fireEvent.click(button);
  expect(await screen.findByText("Explained 1 of 2 clauses")).toBeTruthy();
  expect(mocks.startExplanations).toHaveBeenCalledWith("token", "doc-1");
  expect(screen.queryByText("Connection lost")).toBeNull();
  await nextPoll();
  expect(mocks.getJob).toHaveBeenCalledTimes(2);
  expect(mocks.getJob).toHaveBeenLastCalledWith("token", "job-9");
});

it("asks the page to read the document again right after a start that answers with a job", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0));
  const onChanged = vi.fn();
  render(<ClauseList document={detail} progress={detail.explanation_progress!} onChanged={onChanged} />);
  fireEvent.click(screen.getByRole("button", { name: "Explain clauses" }));
  await screen.findByText("Explained 0 of 2 clauses");
  expect(onChanged).toHaveBeenCalledTimes(1);
  expect(mocks.getJob).not.toHaveBeenCalled();
});

it("shows Explaining clauses on the stage line once a start is clicked, without a reload", async () => {
  const stage = {
    name: "ready" as const, job_id: null, completed: null, total: null, clause_count: 3,
    explained_count: 0, labelled_count: 0, flagged_count: 0, error: null, retry_action: null,
  };
  mocks.getDocument.mockResolvedValue({ ...detail, stage });
  mocks.startExplanations.mockResolvedValue(envelope("queued", 0));
  render(<DocumentPage />);
  const button = await screen.findByRole("button", { name: "Explain clauses" });
  expect(screen.getByText("Ready")).toBeTruthy();
  mocks.getDocument.mockResolvedValue({ ...detail, stage: { ...stage, name: "explaining", job_id: "job-1", completed: 0, total: 3 } });
  fireEvent.click(button);
  expect(await screen.findByText("Explaining clauses (0 of 3)")).toBeTruthy();
});

it("lets a newer job started elsewhere lead after the followed job failed", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const message = "The explanations could not be read. Try again.";
  mocks.getJob.mockResolvedValueOnce(envelope("failed", 1, 0, { code: "explanation_invalid_output", message, retryable: true }));
  const running = (job_id: string) => ({ ...detail, explanation_progress: { status: "running" as const, explained: 0, total: 2, job_id } });
  const { rerender } = render(<ClauseList document={running("job-1")} progress={running("job-1").explanation_progress} onChanged={vi.fn()} />);
  await nextPoll();
  expect(screen.getByText(message)).toBeTruthy();
  // The stage line's "Try again" started job-2; the page passes the re-read document.
  rerender(<ClauseList document={running("job-2")} progress={running("job-2").explanation_progress} onChanged={vi.fn()} />);
  expect(screen.getByText("Explained 0 of 2 clauses")).toBeTruthy();
  expect(screen.queryByText(message)).toBeNull();
  expect((screen.getByRole("button", { name: "Explain clauses" }) as HTMLButtonElement).disabled).toBe(true);
});

it("keeps a kept envelope only while it is the document's current job", () => {
  const running = envelope("running", 1);
  const failed = envelope("failed", 1);
  expect(currentJob(null, "job-2")).toBeNull();
  expect(currentJob(running, "job-2")).toBe(running);
  expect(currentJob(failed, "job-1")).toBe(failed);
  expect(currentJob(failed, "job-2")).toBeNull();
});
