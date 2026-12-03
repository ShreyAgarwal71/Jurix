import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";

import { MatterNotes } from "../src/app/matters/[matterId]/matter-notes";
import type { MatterNote } from "../src/lib/notes";
import { ApiError } from "../src/lib/api";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(),
  api: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    getToken: mocks.getToken,
  }),
}));

vi.mock("../src/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/api")>()),
  apiRequest: mocks.api,
}));

const PATH = "/matters/matter-1/notes";
const OLD = "2026-01-01T12:00:00Z";
const NEW = "2026-01-03T12:00:00Z";
const EDITED = "2026-01-04T12:00:00Z";

const MARKDOWN = [
  "Meeting notes",
  "",
  "**Bold evidence** and *important detail*",
  "",
  "- First item",
  "- Second item",
  "",
  "1. First step",
  "2. Second step",
  "",
  "[Evidence](https://example.com/evidence)",
].join("\n");

let stored: MatterNote[];

function note(id: string, body: string, createdAt = OLD): MatterNote {
  return {
    id,
    matter_id: "matter-1",
    body,
    created_at: createdAt,
    updated_at: createdAt,
  };
}

function card(title: string) {
  return screen.getByRole("heading", { level: 3, name: title }).closest("li")!;
}

function expectFormatting(element: HTMLElement) {
  expect(within(element).getByText("Bold evidence").tagName).toBe("STRONG");

  expect(within(element).getByText("important detail").tagName).toBe("EM");

  expect(element.querySelectorAll("ul > li")).toHaveLength(2);
  expect(element.querySelectorAll("ol > li")).toHaveLength(2);

  expect(
    within(element).getByRole("link", { name: "Evidence" }),
  ).toHaveAttribute("href", "https://example.com/evidence");
}

beforeEach(() => {
  vi.resetAllMocks();
  stored = [];

  HTMLDialogElement.prototype.showModal = function () {
    this.setAttribute("open", "");
  };
  HTMLDialogElement.prototype.close = function () {
    this.removeAttribute("open");
    this.dispatchEvent(new Event("close"));
  };

  mocks.getToken.mockResolvedValue("token");

  mocks.api.mockImplementation(
    async (path: string, _token: string, options?: RequestInit) => {
      const method = options?.method ?? "GET";

      if (path === PATH && method === "GET") {
        return stored.map((row) => ({ ...row }));
      }

      if (path === PATH && method === "POST") {
        const saved = note(
          "new-note",
          JSON.parse(String(options?.body)).body,
          NEW,
        );

        stored.push(saved);
        return saved;
      }

      const id = path.slice(PATH.length + 1);
      const index = stored.findIndex((row) => row.id === id);

      if (path.startsWith(`${PATH}/`) && method === "PATCH" && index >= 0) {
        stored[index] = {
          ...stored[index],
          body: JSON.parse(String(options?.body)).body,
          updated_at: EDITED,
        };

        return stored[index];
      }

      if (path.startsWith(`${PATH}/`) && method === "DELETE" && index >= 0) {
        stored.splice(index, 1);
        return undefined;
      }

      throw new Error(`Unexpected request: ${method} ${path}`);
    },
  );
});

afterEach(cleanup);

it("previews Markdown, creates a note and displays it first with its saved time", async () => {
  stored = [note("old-note", "Older note")];

  render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(await screen.findByRole("button", { name: "New note" }));

  fireEvent.change(screen.getByLabelText("Note"), {
    target: { value: MARKDOWN },
  });

  fireEvent.click(screen.getByRole("button", { name: "Preview" }));

  expectFormatting(screen.getByLabelText("Note preview"));

  fireEvent.click(screen.getByRole("button", { name: "Save note" }));

  await screen.findByRole("heading", { name: "Meeting notes" });

  expect(mocks.api).toHaveBeenCalledWith(PATH, "token", {
    method: "POST",
    body: JSON.stringify({ body: MARKDOWN }),
  });

  expect(
    screen.getAllByRole("heading", { level: 3 }).map((row) => row.textContent),
  ).toEqual(["Meeting notes", "Older note"]);

  expectFormatting(card("Meeting notes"));

  expect(card("Meeting notes").querySelector("time")).toHaveAttribute(
    "datetime",
    NEW,
  );

  expect(
    within(card("Meeting notes")).queryByText(/Edited/),
  ).not.toBeInTheDocument();
});

it("edits in place, preserves the creation date and displays the edited date", async () => {
  stored = [note("note-1", "Original title\nOriginal body")];

  render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Edit Original title",
    }),
  );

  expect(screen.getByLabelText("Note")).toHaveValue(
    "Original title\nOriginal body",
  );

  fireEvent.change(screen.getByLabelText("Note"), {
    target: {
      value: "Updated title\n**Updated body**",
    },
  });

  fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

  await screen.findByRole("heading", { name: "Updated title" });

  expect(mocks.api).toHaveBeenCalledWith(`${PATH}/note-1`, "token", {
    method: "PATCH",
    body: JSON.stringify({
      body: "Updated title\n**Updated body**",
    }),
  });

  expect(
    screen.queryByRole("heading", { name: "Original title" }),
  ).not.toBeInTheDocument();

  expect(within(card("Updated title")).getByText("Updated body").tagName).toBe(
    "STRONG",
  );

  expect(
    Array.from(card("Updated title").querySelectorAll("time"), (row) =>
      row.getAttribute("datetime"),
    ),
  ).toEqual([OLD, EDITED]);

  expect(within(card("Updated title")).getByText(/Edited/)).toBeInTheDocument();
});

it("cancels an edit without sending a PATCH", async () => {
  stored = [note("note-1", "Original note")];

  render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Edit Original note",
    }),
  );

  fireEvent.change(screen.getByLabelText("Note"), {
    target: { value: "Unsaved changes" },
  });

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(
    screen.getByRole("heading", { name: "Original note" }),
  ).toBeInTheDocument();

  expect(
    mocks.api.mock.calls.filter(([, , options]) => options?.method === "PATCH"),
  ).toHaveLength(0);
});

it("deletes only after confirmation and keeps the note when cancelled", async () => {
  stored = [note("note-1", "Delete me")];

  render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Delete Delete me",
    }),
  );

  expect(screen.getByText("Delete this note?")).toBeInTheDocument();

  expect(
    mocks.api.mock.calls.filter(
      ([, , options]) => options?.method === "DELETE",
    ),
  ).toHaveLength(0);

  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(
    screen.getByRole("heading", { name: "Delete me" }),
  ).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Delete Delete me" }));

  fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

  expect(
    await screen.findByText("No notes in this matter yet."),
  ).toBeInTheDocument();

  expect(mocks.api).toHaveBeenCalledWith(`${PATH}/note-1`, "token", {
    method: "DELETE",
  });

  expect(stored).toEqual([]);
});

it("asks in a dialog that keeps Tab inside it and closes on Escape without deleting", async () => {
  stored = [note("note-1", "Keep me")];

  render(<MatterNotes matterId="matter-1" />);

  const trigger = await screen.findByRole("button", { name: "Delete Keep me" });
  trigger.focus();
  fireEvent.click(trigger);

  const dialog = screen.getByRole("dialog", { name: "Delete this note?" });
  const cancel = within(dialog).getByRole("button", { name: "Cancel" });
  const confirm = within(dialog).getByRole("button", { name: "Confirm delete" });
  expect(dialog).toHaveAttribute("open");
  expect(cancel).toHaveFocus();

  confirm.focus();
  fireEvent.keyDown(confirm, { key: "Tab" });
  expect(cancel).toHaveFocus();
  fireEvent.keyDown(cancel, { key: "Tab", shiftKey: true });
  expect(confirm).toHaveFocus();

  fireEvent.keyDown(confirm, { key: "Escape" });

  expect(dialog).not.toHaveAttribute("open");
  expect(trigger).toHaveFocus();
  expect(screen.getByRole("heading", { name: "Keep me" })).toBeInTheDocument();
  expect(mocks.api.mock.calls.filter(([, , options]) => options?.method === "DELETE")).toHaveLength(0);
});

it("sorts an unsorted response newest first and uses each first line as its title", async () => {
  stored = [
    note("old", "**Old title**\nOld body", OLD),
    note("new", "\nNewest title\nMore text", NEW),
  ];

  render(<MatterNotes matterId="matter-1" />);

  await screen.findByRole("heading", { name: "Newest title" });

  expect(
    screen.getAllByRole("heading", { level: 3 }).map((row) => row.textContent),
  ).toEqual(["Newest title", "Old title"]);
});

it("shows HTML as literal text in both the preview and the saved note", async () => {
  const body = [
    "HTML example",
    "<script>window.noteExecuted = true</script>",
    '<img src="x" onerror="alert(1)">',
    "<div>Literal HTML</div>",
  ].join("\n");

  const { container } = render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(await screen.findByRole("button", { name: "New note" }));

  fireEvent.change(screen.getByLabelText("Note"), {
    target: { value: body },
  });

  fireEvent.click(screen.getByRole("button", { name: "Preview" }));

  const preview = screen.getByLabelText("Note preview");

  expect(preview).toHaveTextContent(
    "<script>window.noteExecuted = true</script>",
  );
  expect(preview).toHaveTextContent('<img src="x" onerror="alert(1)">');
  expect(preview).toHaveTextContent("<div>Literal HTML</div>");

  expect(preview.querySelector("script, img, [onerror]")).toBeNull();

  expect(preview.innerHTML).toContain("&lt;script&gt;");

  fireEvent.click(screen.getByRole("button", { name: "Save note" }));

  await screen.findByRole("heading", { name: "HTML example" });

  const saved = card("HTML example");

  expect(saved).toHaveTextContent(
    "<script>window.noteExecuted = true</script>",
  );
  expect(saved).toHaveTextContent('<img src="x" onerror="alert(1)">');
  expect(saved).toHaveTextContent("<div>Literal HTML</div>");

  expect(container.querySelector("script, img, [onerror]")).toBeNull();

  expect(saved.innerHTML).toContain("&lt;script&gt;");
  expect(stored[0].body).toBe(body);
});

it("does not turn a javascript URL into a clickable link", async () => {
  stored = [note("note-1", "Unsafe link\n[Run](javascript:alert%281%29)")];

  render(<MatterNotes matterId="matter-1" />);

  await screen.findByRole("heading", { name: "Unsafe link" });

  expect(
    within(card("Unsafe link")).queryByRole("link"),
  ).not.toBeInTheDocument();

  expect(card("Unsafe link")).toHaveTextContent(
    "[Run](javascript:alert%281%29)",
  );
});

it("shows an ownership failure without displaying private notes or an editor", async () => {
  mocks.api.mockRejectedValue(
    new ApiError("Matter not found.", 404, "matter_not_found"),
  );

  render(<MatterNotes matterId="matter-1" />);

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Matter not found.",
  );

  expect(
    screen.queryByRole("button", { name: "New note" }),
  ).not.toBeInTheDocument();

  expect(screen.queryByRole("heading", { level: 3 })).not.toBeInTheDocument();
});

it("keeps the note visible when deletion fails and allows a retry", async () => {
  stored = [note("note-1", "Keep me")];

  render(<MatterNotes matterId="matter-1" />);

  fireEvent.click(
    await screen.findByRole("button", {
      name: "Delete Keep me",
    }),
  );

  mocks.api.mockRejectedValueOnce(new Error("Unable to delete."));

  fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to delete.",
  );

  expect(screen.getByRole("heading", { name: "Keep me" })).toBeInTheDocument();

  await waitFor(() => {
    expect(
      screen.getByRole("button", { name: "Confirm delete" }),
    ).toBeEnabled();
  });

  fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));

  expect(
    await screen.findByText("No notes in this matter yet."),
  ).toBeInTheDocument();
});


it("retries saving the same unsaved note without losing its text", async () => {
  render(<MatterNotes matterId="matter-1" />);
  fireEvent.click(await screen.findByRole("button", { name: "New note" }));
  fireEvent.change(screen.getByLabelText("Note"), { target: { value: "Keep my draft" } });
  mocks.api.mockRejectedValueOnce(new ApiError("Temporarily unavailable.", 503, "service_unavailable", [], { retryable: true, requestId: "note-retry" }));
  fireEvent.click(screen.getByRole("button", { name: "Save note" }));
  await screen.findByRole("alert");
  expect(screen.getByLabelText("Note")).toHaveValue("Keep my draft");
  fireEvent.click(screen.getByRole("button", { name: "Try again" }));
  await screen.findByRole("heading", { name: "Keep my draft" });
  const writes = mocks.api.mock.calls.filter(([, , options]) => options?.method === "POST");
  expect(writes).toHaveLength(2);
  expect(writes[1]).toEqual(writes[0]);
  expect(stored).toHaveLength(1);
});

it("removes the failed deletion retry when its confirmation is cancelled", async () => {
  stored = [note("note-1", "Keep me")];
  render(<MatterNotes matterId="matter-1" />);
  fireEvent.click(await screen.findByRole("button", { name: "Delete Keep me" }));
  mocks.api.mockRejectedValueOnce(new ApiError("Temporarily unavailable.", 503, "service_unavailable", [], { retryable: true }));
  fireEvent.click(screen.getByRole("button", { name: "Confirm delete" }));
  await screen.findByRole("button", { name: "Try again" });
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
  expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Keep me" })).toBeInTheDocument();
  expect(mocks.api.mock.calls.filter(([, , options]) => options?.method === "DELETE")).toHaveLength(1);
});
