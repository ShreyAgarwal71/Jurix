import { act, useState } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Dialog } from "../src/app/components/ui";
import { DocumentActions } from "../src/app/documents/document-actions";
import type { DocumentSummary } from "../src/lib/documents";

// Where the focus goes when a dialog closes: back to the control that opened it, or, when that
// control is gone with its row, to the page's content (the skip link's target), so the next Tab
// goes on from there and not from the top of the page. Clerk and the documents API are mocked.

const mocks = vi.hoisted(() => ({ token: vi.fn(async () => "token"), rename: vi.fn(), remove: vi.fn() }));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: mocks.token }) }));
vi.mock("../src/lib/documents", async (original) => ({
  ...(await original<typeof import("../src/lib/documents")>()),
  renameDocument: mocks.rename,
  deleteDocument: mocks.remove,
}));

const doc: DocumentSummary = {
  document_id: "doc", title: "Lease", kind: "paste", format: "text", file_name: null, size_bytes: null,
  character_count: 30, status: "ready", created_at: "2026-11-30T00:00:00Z", updated_at: "2026-11-30T00:00:00Z",
  clause_count: 3, disclaimer: "",
};

beforeEach(() => {
  vi.resetAllMocks();
  mocks.token.mockResolvedValue("token");
  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
  };
});
afterEach(cleanup);

function content() {
  return document.getElementById("content")!;
}

// A row with a "Delete" button that opens a dialog; "Confirm delete" removes the row (and its
// button) and closes the dialog, like a deleted note.
function Rows() {
  const [row, setRow] = useState(true);
  const [open, setOpen] = useState(false);
  return (
    <div id="content" tabIndex={-1}>
      {row && <button type="button" onClick={() => setOpen(true)}>Delete</button>}
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title="Delete this note?"
        actions={
          <>
            <button type="button" onClick={() => setOpen(false)}>Cancel</button>
            <button type="button" onClick={() => { setRow(false); setOpen(false); }}>Confirm delete</button>
          </>
        }
      >
        <p>This cannot be undone.</p>
      </Dialog>
    </div>
  );
}

describe("Dialog", () => {
  it("gives the focus back to the button that opened it while that button is still there", () => {
    render(<Rows />);
    const trigger = screen.getByRole("button", { name: "Delete" });
    trigger.focus();
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(document.activeElement).toBe(trigger);
  });

  it("gives the focus to the page's content when the button that opened it is gone", () => {
    render(<Rows />);
    const trigger = screen.getByRole("button", { name: "Delete" });
    trigger.focus();
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));
    expect(trigger.isConnected).toBe(false);
    expect(document.activeElement).toBe(content());
  });

  it("does not move the focus when it is mounted closed", () => {
    render(<button type="button">Elsewhere</button>);
    const elsewhere = screen.getByRole("button", { name: "Elsewhere" });
    elsewhere.focus();
    render(
      <div id="content" tabIndex={-1}>
        <Dialog open={false} onClose={() => {}} title="Delete this note?">
          <p>This cannot be undone.</p>
        </Dialog>
      </div>,
    );
    expect(document.activeElement).toBe(elsewhere);
  });
});

describe("the document delete dialog", () => {
  it("gives the focus back to Delete after Cancel", () => {
    render(<DocumentActions document={doc} onRenamed={vi.fn()} onDeleted={vi.fn()} />);
    const trigger = screen.getByRole("button", { name: "Delete Lease" });
    trigger.focus();
    fireEvent.click(trigger);
    // A browser's showModal puts the focus in the dialog; the mocked one does not.
    const cancel = screen.getByRole("button", { name: "Cancel" });
    cancel.focus();
    fireEvent.click(cancel);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("gives the focus to the page's content after a confirmed delete", async () => {
    mocks.remove.mockResolvedValue(undefined);
    const deleted = vi.fn();
    render(
      <div id="content" tabIndex={-1}>
        <DocumentActions document={doc} onRenamed={vi.fn()} onDeleted={deleted} />
      </div>,
    );
    const trigger = screen.getByRole("button", { name: "Delete Lease" });
    trigger.focus();
    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("button", { name: "Delete document" }));
    await act(async () => {});
    expect(deleted).toHaveBeenCalledTimes(1);
    expect(deleted).toHaveBeenCalledWith("doc");
    expect(document.activeElement).toBe(content());
  });
});
