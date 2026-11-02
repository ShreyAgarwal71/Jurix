import { act } from "react";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import DocumentPage from "../src/app/documents/[documentId]/page";
import { POLL_MS } from "../src/app/documents/[documentId]/explanations";
import type { DocumentDetail, JobEnvelope } from "../src/lib/documents";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  getDocument: vi.fn(), startExplanations: vi.fn(), getJob: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ documentId: "doc-1" }) }));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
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
  expect(mocks.getDocument).toHaveBeenCalledTimes(2);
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
  expect(mocks.getDocument).toHaveBeenCalledTimes(2);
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
