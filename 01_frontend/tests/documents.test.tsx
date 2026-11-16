import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import DocumentsPage from "../src/app/documents/page";
import DocumentPage from "../src/app/documents/[documentId]/page";
import { DocumentPasteForm } from "../src/app/documents/document-paste-form";
import { DocumentUploadForm } from "../src/app/documents/document-upload-form";
import { ApiError } from "../src/lib/api";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  getDocuments: vi.fn(), getDocument: vi.fn(),
  pasteDocument: vi.fn(), uploadDocument: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ documentId: "doc-1" }) }));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
// The document page's clause questions (T-128) and the Settings default it reads: no real request.
vi.mock("../src/lib/clause-questions", () => ({ listClauseQuestions: async () => [], askClauseQuestion: async () => { throw new Error("Unexpected question"); } }));
vi.mock("../src/lib/settings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/settings")>()),
  getSettings: async () => ({ default_jurisdiction: null }),
}));
vi.mock("../src/lib/documents", () => ({ getDocuments: mocks.getDocuments, getDocument: mocks.getDocument, pasteDocument: mocks.pasteDocument, uploadDocument: mocks.uploadDocument, startExplanations: vi.fn(), getJob: vi.fn() }));

const summary = (id = "doc-1", title = "Lease") => ({
  document_id: id, title, kind: "paste", format: "text", file_name: null,
  size_bytes: null, character_count: 12, status: "ready", clause_count: 1,
  created_at: "2026-10-30T12:00:00Z", updated_at: "2026-10-30T12:00:00Z", disclaimer: "Research, not legal advice.",
});
const sourceText = "<script>alert('example')</script>\nRent terms.";
const detail = {
  ...summary(),
  character_count: sourceText.length,
  text: sourceText,
  clauses: [{
    clause_id: "clause-1", position: 1, heading: null, text: sourceText,
    start_char: 0, end_char: sourceText.length, heading_path: [],
    section_position: null, is_continuation: false,
  }],
};
const page = (documents = [summary()], next_cursor: string | null = null) => ({ documents, next_cursor, disclaimer: "Research, not legal advice." });

afterEach(cleanup);
beforeEach(() => {
  vi.resetAllMocks();
  mocks.getToken.mockResolvedValue("token");
  mocks.getDocuments.mockResolvedValue(page());
  mocks.getDocument.mockResolvedValue(detail);
  mocks.pasteDocument.mockResolvedValue(detail);
  mocks.uploadDocument.mockResolvedValue(detail);
});

it("shows limits, document metadata and the correct Open link", async () => {
  render(<DocumentsPage />);
  const link = await screen.findByRole("link", { name: "Open Lease" });
  expect(link.getAttribute("href")).toBe("/documents/doc-1");
  expect(screen.getByText(/Upload a PDF, DOCX, or TXT file up to 20 MB/)).toBeTruthy();
  expect(screen.getByText(/1 clauses/)).toBeTruthy();
});

it("shows a meaningful empty list", async () => {
  mocks.getDocuments.mockResolvedValue(page([]));
  render(<DocumentsPage />);
  expect(await screen.findByText(/haven’t uploaded or pasted/)).toBeTruthy();
});

it("appends another page without duplicate documents and hides the finished cursor", async () => {
  mocks.getDocuments.mockResolvedValueOnce(page([summary()], "doc-1"))
    .mockResolvedValueOnce(page([summary(), summary("doc-2", "Terms")]));
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
  expect(await screen.findByRole("link", { name: "Open Terms" })).toBeTruthy();
  expect(screen.getAllByRole("link", { name: "Open Lease" })).toHaveLength(1);
  expect(mocks.getDocuments).toHaveBeenLastCalledWith("token", "doc-1");
  expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
});

it("keeps existing documents when the next page fails", async () => {
  mocks.getDocuments.mockResolvedValueOnce(page([summary()], "doc-1")).mockRejectedValueOnce(new Error("Connection lost"));
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Connection lost");
  expect(screen.getByRole("link", { name: "Open Lease" })).toBeTruthy();
  expect((screen.getByRole("button", { name: "Load more" }) as HTMLButtonElement).disabled).toBe(false);
});

it("links to terms and hides forms when acceptance is required", async () => {
  mocks.getDocuments.mockRejectedValue(new ApiError("Accept terms", 403, "terms_acceptance_required"));
  render(<DocumentsPage />);
  expect(await screen.findByRole("link", { name: "current research terms" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Upload document" })).toBeNull();
});

it("retries a failed initial load", async () => {
  mocks.getDocuments.mockRejectedValueOnce(new Error("Connection lost")).mockResolvedValueOnce(page());
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: "Open Lease" })).toBeTruthy();
});

it("counts Unicode code points and saves the exact pasted text", async () => {
  const onSaved = vi.fn();
  render(<DocumentPasteForm onSaved={onSaved} />);
  fireEvent.change(screen.getByLabelText("Document text"), { target: { value: " 🏠\n" } });
  expect(screen.getByText("3 / 100,000 characters")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Save pasted document" }));
  expect(await screen.findByText("Document saved.")).toBeTruthy();
  expect(mocks.pasteDocument).toHaveBeenCalledWith("token", " 🏠\n", undefined);
  expect(onSaved).toHaveBeenCalledTimes(1);
  expect((screen.getByLabelText("Document text") as HTMLTextAreaElement).value).toBe("");
});

it("prevents over-limit pasted text from being submitted", () => {
  render(<DocumentPasteForm onSaved={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Document text"), { target: { value: "x".repeat(100001) } });
  expect((screen.getByRole("button", { name: "Save pasted document" }) as HTMLButtonElement).disabled).toBe(true);
  expect(mocks.pasteDocument).not.toHaveBeenCalled();
});

it("retains pasted text after a server error", async () => {
  mocks.pasteDocument.mockRejectedValue(new Error("Save failed"));
  render(<DocumentPasteForm onSaved={vi.fn()} />);
  fireEvent.change(screen.getByLabelText("Document text"), { target: { value: "Terms" } });
  fireEvent.click(screen.getByRole("button", { name: "Save pasted document" }));
  await screen.findByRole("alert");
  expect((screen.getByLabelText("Document text") as HTMLTextAreaElement).value).toBe("Terms");
});

it.each(["lease.pdf", "lease.docx", "lease.TXT"])("uploads %s and refreshes after success", async (name) => {
  const onSaved = vi.fn();
  render(<DocumentUploadForm onSaved={onSaved} />);
  const file = new File(["Fixture"], name);
  fireEvent.change(screen.getByLabelText("Contract file"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
  expect(await screen.findByText("Document uploaded.")).toBeTruthy();
  expect(mocks.uploadDocument).toHaveBeenCalledWith("token", file, undefined);
  expect(onSaved).toHaveBeenCalledTimes(1);
});

it.each(["unsupported", "oversize", "empty"])("rejects an %s file before the API call", async (kind) => {
  render(<DocumentUploadForm onSaved={vi.fn()} />);
  const file = new File(kind === "empty" ? [] : ["Fixture"], kind === "unsupported" ? "image.png" : "lease.txt");
  if (kind === "oversize") Object.defineProperty(file, "size", { value: 20000001 });
  fireEvent.change(screen.getByLabelText("Contract file"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
  await screen.findByRole("alert");
  expect(mocks.uploadDocument).not.toHaveBeenCalled();
});

it("refreshes the document list after saving pasted text", async () => {
  mocks.getDocuments.mockResolvedValueOnce(page([])).mockResolvedValueOnce(page());
  render(<DocumentsPage />);
  await screen.findByText(/haven’t uploaded or pasted/);
  fireEvent.change(screen.getByLabelText("Document text"), { target: { value: "Terms" } });
  fireEvent.click(screen.getByRole("button", { name: "Save pasted document" }));
  expect(await screen.findByRole("link", { name: "Open Lease" })).toBeTruthy();
  expect(mocks.getDocuments).toHaveBeenCalledTimes(2);
});

it("opens the stored document and displays each clause once as text, not HTML", async () => {
  const { container } = render(<DocumentPage />);
  await screen.findByRole("heading", { name: "Lease" });
  expect(mocks.getDocument).toHaveBeenCalledWith("token", "doc-1");
  expect(container.querySelector("script")).toBeNull();
  expect(screen.getAllByText(/<script>alert/)).toHaveLength(1);
  expect(screen.getAllByRole("heading", { name: "Clause 1" })).toHaveLength(1);
});

it("shows the same not-found UI for an inaccessible document", async () => {
  mocks.getDocument.mockRejectedValue(new ApiError("Document not found", 404, "document_not_found"));
  render(<DocumentPage />);
  expect(await screen.findByRole("heading", { name: "Document not found" })).toBeTruthy();
});

it("retries document loading after a transient failure", async () => {
  mocks.getDocument.mockRejectedValueOnce(new Error("Connection lost")).mockResolvedValueOnce(detail);
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.getByRole("heading", { name: "Lease" })).toBeTruthy());
});
