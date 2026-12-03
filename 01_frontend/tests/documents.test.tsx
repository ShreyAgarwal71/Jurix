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
  renameDocument: vi.fn(), deleteDocument: vi.fn(), push: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/navigation", () => ({ useParams: () => ({ documentId: "doc-1" }), useRouter: () => ({ push: mocks.push }) }));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
// The document page's clause questions (T-128) and the Settings default it reads: no real request.
vi.mock("../src/lib/clause-questions", () => ({ listClauseQuestions: async () => [], askClauseQuestion: async () => { throw new Error("Unexpected question"); } }));
vi.mock("../src/lib/settings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/settings")>()),
  getSettings: async () => ({ default_jurisdiction: null }),
}));
vi.mock("../src/lib/documents", () => ({ getDocuments: mocks.getDocuments, getDocument: mocks.getDocument, pasteDocument: mocks.pasteDocument, uploadDocument: mocks.uploadDocument, renameDocument: mocks.renameDocument, deleteDocument: mocks.deleteDocument, startExplanations: vi.fn(), getJob: vi.fn() }));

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
  mocks.getDocuments.mockResolvedValueOnce(page([summary()], "doc-1")).mockRejectedValueOnce(new ApiError("Connection lost", 0, "network_error", [], { retryable: true, requestId: "req-retry" }));
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Load more" }));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", "Connection lost");
  expect(screen.getByRole("link", { name: "Open Lease" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Load more" })).toBeNull();
  expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  expect(screen.getByText("Reference: network_error, request req-retry")).toBeTruthy();
  mocks.getDocuments.mockResolvedValueOnce(page([summary("doc-2", "Terms")]));
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByRole("link", { name: "Open Terms" })).toBeTruthy();
  expect(mocks.getDocuments).toHaveBeenLastCalledWith("token", "doc-1");
  expect(screen.getByRole("link", { name: "Open Lease" })).toBeTruthy();
});

it("links to terms and hides forms when acceptance is required", async () => {
  mocks.getDocuments.mockRejectedValue(new ApiError("Accept terms", 403, "terms_acceptance_required"));
  render(<DocumentsPage />);
  expect(await screen.findByRole("link", { name: "current research terms" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Upload document" })).toBeNull();
});

it("retries a failed initial load", async () => {
  mocks.getDocuments.mockRejectedValueOnce(new ApiError("Connection lost", 0, "network_error", [], { retryable: true, requestId: "req-retry" })).mockResolvedValueOnce(page());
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

// The unsupported and oversize sentences are the API's own for the same refusals.
it.each([
  ["unsupported", "Upload failed: unsupported file type. Choose a PDF, DOCX, or TXT file."],
  ["oversize", "Upload failed: file over 20 MB. Try a smaller file."],
  ["empty", "The selected file is empty. Choose another file."],
])("rejects an %s file before the API call", async (kind, message) => {
  render(<DocumentUploadForm onSaved={vi.fn()} />);
  const file = new File(kind === "empty" ? [] : ["Fixture"], kind === "unsupported" ? "image.png" : "lease.txt");
  if (kind === "oversize") Object.defineProperty(file, "size", { value: 20000001 });
  fireEvent.change(screen.getByLabelText("Contract file"), { target: { files: [file] } });
  fireEvent.click(screen.getByRole("button", { name: "Upload document" }));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent", message);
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
  mocks.getDocument.mockRejectedValueOnce(new ApiError("Connection lost", 0, "network_error", [], { retryable: true, requestId: "req-retry" })).mockResolvedValueOnce(detail);
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Try again" }));
  await waitFor(() => expect(screen.getByRole("heading", { name: "Lease" })).toBeTruthy());
});


it("shows a nonretryable initial error with its reference and no retry button", async () => {
  mocks.getDocuments.mockRejectedValueOnce(new ApiError(
    "This list position is invalid. Reload the list.", 422, "invalid_cursor", [],
    { retryable: false, requestId: "req-invalid" },
  ));
  render(<DocumentsPage />);
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent", "This list position is invalid. Reload the list.",
  );
  expect(screen.getByText("Reference: invalid_cursor, request req-invalid")).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Try again"})).toBeNull();
});

it("keeps the document-not-found heading and server reference without a retry", async () => {
  mocks.getDocument.mockRejectedValue(new ApiError(
    "Document not found. Return to your documents list.", 404, "document_not_found", [],
    {retryable: false, requestId: "req-missing"},
  ));
  render(<DocumentPage />);
  expect(await screen.findByRole("heading", {name: "Document not found"})).toBeTruthy();
  expect(screen.getByRole("alert").textContent).toContain("Return to your documents list.");
  expect(screen.getByText("Reference: document_not_found, request req-missing")).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Try again"})).toBeNull();
});

it("keeps the terms link and server reference without retrying", async () => {
  mocks.getDocument.mockRejectedValue(new ApiError(
    "Accept the current research terms to continue.", 403, "terms_acceptance_required", [],
    {retryable: false, requestId: "req-terms"},
  ));
  render(<DocumentPage />);
  expect(await screen.findByRole("link", {name: "current research terms"})).toHaveProperty("pathname", "/terms");
  expect(screen.getByText("Reference: terms_acceptance_required, request req-terms")).toBeTruthy();
  expect(screen.queryByRole("button", {name: "Try again"})).toBeNull();
});


it("retries pasted text through the real form with its title preserved", async () => {
  mocks.pasteDocument.mockRejectedValueOnce(new ApiError(
    "Saving failed. Try again.", 503, "model_unavailable", [],
    {retryable: true, requestId: "req-paste"},
  )).mockResolvedValueOnce(detail);
  const saved = vi.fn();
  const {container} = render(<DocumentPasteForm onSaved={saved} />);
  expect(container.querySelectorAll("form")).toHaveLength(1);
  fireEvent.change(screen.getByLabelText("Title (optional)"), {target:{value:"My lease"}});
  fireEvent.change(screen.getByLabelText("Document text"), {target:{value:"Original contract text"}});
  fireEvent.click(screen.getByRole("button", {name:"Save pasted document"}));
  expect(await screen.findByText("Reference: model_unavailable, request req-paste")).toBeTruthy();
  expect((screen.getByLabelText("Document text") as HTMLTextAreaElement).value).toBe("Original contract text");
  fireEvent.click(screen.getByRole("button", {name:"Try again"}));
  await screen.findByText("Document saved.");
  expect(mocks.pasteDocument).toHaveBeenLastCalledWith("token", "Original contract text", "My lease");
  expect(mocks.pasteDocument).toHaveBeenCalledTimes(2);
  expect(saved).toHaveBeenCalledTimes(1);
});


it("retries the selected upload with its title and reference preserved", async () => {
  mocks.uploadDocument.mockRejectedValueOnce(new ApiError(
    "Upload processing is unavailable. Try again.", 503, "document_worker_unavailable", [],
    {retryable: true, requestId: "req-upload"},
  )).mockResolvedValueOnce(detail);
  const saved = vi.fn();
  const {container} = render(<DocumentUploadForm onSaved={saved} />);
  expect(container.querySelectorAll("form")).toHaveLength(1);
  const file = new File(["Contract text"], "lease.txt", {type:"text/plain"});
  fireEvent.change(screen.getByLabelText("Contract file"), {target:{files:[file]}});
  fireEvent.change(screen.getByLabelText("Title (optional)"), {target:{value:"My uploaded lease"}});
  fireEvent.click(screen.getByRole("button", {name:"Upload document"}));
  await screen.findByText("Reference: document_worker_unavailable, request req-upload");
  expect((screen.getByLabelText("Contract file") as HTMLInputElement).files?.[0]).toBe(file);
  fireEvent.click(screen.getByRole("button", {name:"Try again"}));
  await screen.findByText("Document uploaded.");
  expect(mocks.uploadDocument).toHaveBeenCalledTimes(2);
  expect(mocks.uploadDocument).toHaveBeenLastCalledWith("token",file,"My uploaded lease");
  expect(saved).toHaveBeenCalledTimes(1);
});

it("does not offer a retry for an unsupported upload", async () => {
  render(<DocumentUploadForm onSaved={vi.fn()} />);
  const file=new File(["image"], "image.png", {type:"image/png"});
  fireEvent.change(screen.getByLabelText("Contract file"),{target:{files:[file]}});
  fireEvent.click(screen.getByRole("button",{name:"Upload document"}));
  expect(await screen.findByRole("alert")).toHaveProperty("textContent","Upload failed: unsupported file type. Choose a PDF, DOCX, or TXT file.");
  expect(screen.queryByRole("button",{name:"Try again"})).toBeNull();
  expect(mocks.uploadDocument).not.toHaveBeenCalled();
});

it("renames a document card without discarding the other loaded cards", async () => {
  mocks.getDocuments.mockResolvedValue(page([summary(), summary("doc-2", "Other lease")], "doc-2"));
  mocks.renameDocument.mockResolvedValue({...detail, title: "New lease title"});
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", {name: "Rename Lease"}));
  fireEvent.change(screen.getByLabelText("Title"), {target: {value: "New lease title"}});
  fireEvent.click(screen.getByRole("button", {name: "Save title"}));
  await screen.findByRole("heading", {name: "New lease title"});
  expect(screen.getByRole("link", {name: "Open Other lease"})).toBeTruthy();
  expect(screen.getByRole("button", {name: "Load more"})).toBeTruthy();
});

it("deletes a card and moves a deleted pagination anchor to the last remaining card", async () => {
  HTMLDialogElement.prototype.showModal = function () {this.setAttribute("open", "");};
  HTMLDialogElement.prototype.close = function () {this.removeAttribute("open");};
  mocks.getDocuments.mockResolvedValueOnce(page([summary(), summary("doc-2", "Other lease")], "doc-2"))
    .mockResolvedValueOnce(page([summary("doc-3", "Older lease")]));
  mocks.deleteDocument.mockResolvedValue(undefined);
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", {name: "Delete Other lease"}));
  fireEvent.click(screen.getByRole("button", {name: "Delete document"}));
  await waitFor(() => expect(screen.queryByRole("link", {name: "Open Other lease"})).toBeNull());
  fireEvent.click(screen.getByRole("button", {name: "Load more"}));
  await screen.findByRole("link", {name: "Open Older lease"});
  expect(mocks.getDocuments).toHaveBeenLastCalledWith("token", "doc-1");
  expect(screen.getByRole("link", {name: "Open Lease"})).toBeTruthy();
});

it("updates the detail heading after rename and returns to Documents after deletion", async () => {
  HTMLDialogElement.prototype.showModal = function () {this.setAttribute("open", "");};
  HTMLDialogElement.prototype.close = function () {this.removeAttribute("open");};
  mocks.renameDocument.mockResolvedValue({...detail, title: "Renamed lease"});
  mocks.deleteDocument.mockResolvedValue(undefined);
  render(<DocumentPage />);
  fireEvent.click(await screen.findByRole("button", {name: "Rename Lease"}));
  fireEvent.change(screen.getByLabelText("Title"), {target: {value: "Renamed lease"}});
  fireEvent.click(screen.getByRole("button", {name: "Save title"}));
  await screen.findByRole("heading", {name: "Renamed lease"});
  fireEvent.click(screen.getByRole("button", {name: "Delete Renamed lease"}));
  fireEvent.click(screen.getByRole("button", {name: "Delete document"}));
  await waitFor(() => expect(mocks.push).toHaveBeenCalledWith("/documents"));
});

it("reloads the first page when deleting its only card would remove the pagination anchor", async () => {
  HTMLDialogElement.prototype.showModal = function () {this.setAttribute("open", "");};
  HTMLDialogElement.prototype.close = function () {this.removeAttribute("open");};
  mocks.getDocuments.mockResolvedValueOnce(page([summary()], "doc-1"))
    .mockResolvedValueOnce(page([summary("doc-2", "Remaining lease")]));
  mocks.deleteDocument.mockResolvedValue(undefined);
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole("button", {name: "Delete Lease"}));
  fireEvent.click(screen.getByRole("button", {name: "Delete document"}));
  await screen.findByRole("link", {name: "Open Remaining lease"});
  expect(mocks.getDocuments).toHaveBeenCalledTimes(2);
  expect(mocks.getDocuments).toHaveBeenLastCalledWith("token");
});
