import { ApiError } from "../src/lib/api";
import "@testing-library/jest-dom/vitest";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AddToMatterButton } from "../src/app/components/add-to-matter-button";
import { MatterItems } from "../src/app/matters/[matterId]/matter-items";
import type { ItemType, Matter, MatterItem } from "../src/lib/matters";

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(),
  getMatters: vi.fn(),
  createMatter: vi.fn(),
  addMatterItem: vi.fn(),
  getSourceItemType: vi.fn(),
  getMatterItems: vi.fn(),
  removeMatterItem: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    getToken: mocks.getToken,
  }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/matters", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/matters")>()),
  getMatters: mocks.getMatters,
  createMatter: mocks.createMatter,
  addMatterItem: mocks.addMatterItem,
  getSourceItemType: mocks.getSourceItemType,
  getMatterItems: mocks.getMatterItems,
  removeMatterItem: mocks.removeMatterItem,
}));

const matter: Matter = {
  id: "m1",
  name: "Deposit dispute",
  description: null,
  jurisdiction: "US-IN",
  status: "open",
  tags: [],
  research_query_id: null,
  created_at: "2026-10-31T12:00:00Z",
  updated_at: "2026-10-31T12:00:00Z",
};

const archived: Matter = {
  ...matter,
  id: "m2",
  name: "Old lease",
  status: "archived",
};

const created: Matter = {
  ...matter,
  id: "m3",
  name: "New dispute",
};

const items: MatterItem[] = [
  {
    id: "saved-answer",
    matter_id: "m1",
    item_type: "answer",
    item_id: "a1",
    added_at: matter.created_at,
    title: "Research answer",
    citation: null,
    href: "/research/answer?retrieval_id=r1",
  },
  {
    id: "saved-case",
    matter_id: "m1",
    item_type: "case",
    item_id: "101",
    added_at: matter.created_at,
    title: "Example v. Landlord",
    citation: "123 N.E.3d 456",
    href: "/sources/101",
  },
  {
    id: "saved-statute",
    matter_id: "m1",
    item_type: "statute",
    item_id: "102",
    added_at: matter.created_at,
    title: "Security deposits",
    citation: "Ind. Code 32-31-3",
    href: "/sources/102",
  },
  {
    id: "saved-document",
    matter_id: "m1",
    item_type: "document",
    item_id: "d1",
    added_at: matter.created_at,
    title: "Lease agreement",
    citation: null,
    href: "/documents/d1",
  },
];

beforeEach(() => {
  vi.resetAllMocks();

  mocks.getToken.mockResolvedValue("test-token");
  mocks.getMatters.mockResolvedValue([matter, archived]);
  mocks.createMatter.mockResolvedValue(created);
  mocks.addMatterItem.mockResolvedValue(items[0]);
  mocks.getSourceItemType.mockResolvedValue("case");
  mocks.getMatterItems.mockResolvedValue(items);
  mocks.removeMatterItem.mockResolvedValue(undefined);
});

afterEach(cleanup);

function deferred<T>() {
  let resolve!: (value: T) => void;

  const promise = new Promise<T>((done) => {
    resolve = done;
  });

  return { promise, resolve };
}

async function openPicker() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Add to matter",
    }),
  );

  return screen.findByRole("button", {
    name: matter.name,
  });
}

describe("T-61: AddToMatterButton", () => {
  it("loads lazily and renders open and archived matter choices", async () => {
    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    expect(mocks.getMatters).not.toHaveBeenCalled();

    const trigger = screen.getByRole("button", {
      name: "Add to matter",
    });

    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await openPicker();

    expect(trigger).toHaveAttribute("aria-expanded", "true");

    expect(mocks.getMatters).toHaveBeenCalledExactlyOnceWith("test-token");

    expect(
      screen.getByRole("button", {
        name: "Old lease (Archived)",
      }),
    ).toBeInTheDocument();

    expect(screen.getByLabelText("New matter")).toHaveAttribute(
      "maxlength",
      "120",
    );

    fireEvent.click(trigger);

    expect(
      screen.queryByRole("group", {
        name: "Add to matter",
      }),
    ).not.toBeInTheDocument();

    fireEvent.click(trigger);

    // Reopening the picker reuses the loaded matters.
    expect(mocks.getMatters).toHaveBeenCalledTimes(1);
  });

  it.each<ItemType>(["answer", "case", "statute", "document"])(
    "adds a %s to the chosen matter and shows confirmation",
    async (itemType) => {
      render(<AddToMatterButton itemType={itemType} itemId="resource-1" />);

      fireEvent.click(await openPicker());

      const added = await screen.findByRole("button", {
        name: "Added to Deposit dispute",
      });

      expect(added).toHaveAttribute("aria-expanded", "false");

      expect(mocks.addMatterItem).toHaveBeenCalledExactlyOnceWith(
        "test-token",
        "m1",
        itemType,
        "resource-1",
      );

      expect(mocks.getSourceItemType).not.toHaveBeenCalled();

      expect(
        screen.queryByRole("group", {
          name: "Add to matter",
        }),
      ).not.toBeInTheDocument();
    },
  );

  it("resolves the source type when itemType is omitted", async () => {
    render(<AddToMatterButton itemId="101" />);

    fireEvent.click(await openPicker());

    await screen.findByRole("button", {
      name: "Added to Deposit dispute",
    });

    expect(mocks.getSourceItemType).toHaveBeenCalledWith("test-token", "101");

    expect(mocks.addMatterItem).toHaveBeenCalledWith(
      "test-token",
      "m1",
      "case",
      "101",
    );
  });

  it("uses a label to distinguish source buttons", () => {
    render(<AddToMatterButton itemId="101" label="Example v. Landlord" />);

    expect(
      screen.getByRole("button", {
        name: "Add Example v. Landlord to matter",
      }),
    ).toBeInTheDocument();
  });

  it("shows loading while matters are fetched", async () => {
    const pending = deferred<Matter[]>();

    mocks.getMatters.mockReturnValueOnce(pending.promise);

    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Add to matter",
      }),
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "Loading your matters",
    );

    await act(async () => {
      pending.resolve([matter]);
    });

    expect(
      await screen.findByRole("button", {
        name: matter.name,
      }),
    ).toBeInTheDocument();
  });

  it("retries a failed matter lookup", async () => {
    mocks.getMatters.mockRejectedValueOnce(new ApiError("Matters unavailable.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));

    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Add to matter",
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Matters unavailable.",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Try again",
      }),
    );

    expect(
      await screen.findByRole("button", {
        name: matter.name,
      }),
    ).toBeInTheDocument();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("allows creating a matter from the empty state and trims its name", async () => {
    mocks.getMatters.mockResolvedValueOnce([]);

    render(<AddToMatterButton itemType="statute" itemId="102" />);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Add to matter",
      }),
    );

    expect(
      await screen.findByText("You have no matters yet."),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("New matter"), {
      target: {
        value: "  New dispute  ",
      },
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Create and add",
      }),
    );

    await screen.findByRole("button", {
      name: "Added to New dispute",
    });

    expect(mocks.createMatter).toHaveBeenCalledExactlyOnceWith("test-token", {
      name: "New dispute",
    });

    expect(mocks.addMatterItem).toHaveBeenCalledWith(
      "test-token",
      "m3",
      "statute",
      "102",
    );
  });

  it("rejects a blank new-matter name without creating anything", async () => {
    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    await openPicker();

    fireEvent.change(screen.getByLabelText("New matter"), {
      target: { value: "   " },
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Create and add",
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Name is required.",
    );

    expect(mocks.createMatter).not.toHaveBeenCalled();
    expect(mocks.addMatterItem).not.toHaveBeenCalled();
  });

  it("reuses a newly created matter if attaching the item fails", async () => {
    mocks.addMatterItem.mockRejectedValueOnce(new ApiError("Attach failed.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));

    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    await openPicker();

    fireEvent.change(screen.getByLabelText("New matter"), {
      target: { value: "New dispute" },
    });

    fireEvent.click(
      screen.getByRole("button", {
        name: "Create and add",
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Attach failed.",
    );

    expect(
      screen.getByText(/Created New dispute, but the item/),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Try again",
      }),
    );

    await screen.findByRole("button", {
      name: "Added to New dispute",
    });

    // Retrying attachment must not create another matter.
    expect(mocks.createMatter).toHaveBeenCalledTimes(1);
    expect(mocks.addMatterItem).toHaveBeenCalledTimes(2);

    expect(mocks.addMatterItem).toHaveBeenLastCalledWith(
      "test-token",
      "m3",
      "answer",
      "a1",
    );
  });

  it("disables choices during an add and allows retry after failure", async () => {
    mocks.addMatterItem.mockRejectedValueOnce(new Error("Add failed."));

    render(<AddToMatterButton itemType="answer" itemId="a1" />);

    fireEvent.click(await openPicker());

    expect(await screen.findByRole("alert")).toHaveTextContent("Add failed.");

    const pending = deferred<MatterItem>();

    mocks.addMatterItem.mockReturnValueOnce(pending.promise);

    fireEvent.click(
      screen.getByRole("button", {
        name: matter.name,
      }),
    );

    expect(
      screen.getByRole("button", {
        name: matter.name,
      }),
    ).toBeDisabled();

    expect(
      screen.getByRole("button", {
        name: "Old lease (Archived)",
      }),
    ).toBeDisabled();

    await act(async () => {
      pending.resolve(items[0]);
    });

    await screen.findByRole("button", {
      name: "Added to Deposit dispute",
    });

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});

describe("T-61: MatterItems", () => {
  it("groups items by type and renders original links, citations and added dates", async () => {
    render(<MatterItems matterId="m1" />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading saved items");

    await screen.findByRole("link", {
      name: "Research answer",
    });

    expect(mocks.getMatterItems).toHaveBeenCalledExactlyOnceWith(
      "test-token",
      "m1",
    );

    for (const heading of ["Answers", "Cases", "Statutes", "Documents"]) {
      expect(
        screen.getByRole("heading", {
          name: heading,
        }),
      ).toBeInTheDocument();
    }

    for (const item of items) {
      const link = screen.getByRole("link", {
        name: item.title,
      });

      expect(link).toHaveAttribute("href", item.href);

      const row = link.closest("li")!;

      if (item.citation) {
        expect(within(row).getByText(item.citation)).toBeInTheDocument();
      }

      const time = row.querySelector("time")!;

      expect(time).toHaveAttribute("datetime", item.added_at);

      expect(time).toHaveTextContent(
        new Date(item.added_at).toLocaleDateString(),
      );
    }
  });

  it("renders an empty state without empty type groups", async () => {
    mocks.getMatterItems.mockResolvedValueOnce([]);

    render(<MatterItems matterId="m1" />);

    expect(
      await screen.findByText("Nothing saved in this matter yet."),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("heading", {
        name: "Answers",
      }),
    ).not.toBeInTheDocument();

    expect(
      screen.queryByRole("button", {
        name: /^Remove /,
      }),
    ).not.toBeInTheDocument();
  });

  it("retries a failed item lookup", async () => {
    mocks.getMatterItems.mockRejectedValueOnce(new ApiError("Items unavailable.", 503, "model_unavailable", [], {retryable: true, requestId: "req-retry"}));

    render(<MatterItems matterId="m1" />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Items unavailable.",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Try again",
      }),
    );

    expect(
      await screen.findByRole("link", {
        name: "Research answer",
      }),
    ).toBeInTheDocument();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("removes only the association and leaves other original links intact", async () => {
    render(<MatterItems matterId="m1" />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "Remove Research answer",
      }),
    );

    await waitFor(() => {
      expect(
        screen.queryByRole("link", {
          name: "Research answer",
        }),
      ).not.toBeInTheDocument();
    });

    expect(mocks.removeMatterItem).toHaveBeenCalledExactlyOnceWith(
      "test-token",
      "m1",
      "saved-answer",
    );

    expect(screen.getAllByRole("link")).toHaveLength(3);

    expect(
      screen.getByRole("link", {
        name: "Lease agreement",
      }),
    ).toHaveAttribute("href", "/documents/d1");

    expect(
      screen.queryByRole("heading", {
        name: "Answers",
      }),
    ).not.toBeInTheDocument();
  });

  it("keeps items visible and disables removal controls until deletion completes", async () => {
    const pending = deferred<void>();

    mocks.removeMatterItem.mockReturnValueOnce(pending.promise);

    render(<MatterItems matterId="m1" />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "Remove Research answer",
      }),
    );

    for (const button of screen.getAllByRole("button", {
      name: /^Remove /,
    })) {
      expect(button).toBeDisabled();
    }

    expect(
      screen.getByRole("button", {
        name: "Remove Research answer",
      }),
    ).toHaveTextContent("Removing");

    expect(
      screen.getByRole("link", {
        name: "Research answer",
      }),
    ).toBeInTheDocument();

    await act(async () => {
      pending.resolve();
    });

    await waitFor(() => {
      expect(
        screen.queryByRole("link", {
          name: "Research answer",
        }),
      ).not.toBeInTheDocument();
    });

    for (const button of screen.getAllByRole("button", {
      name: /^Remove /,
    })) {
      expect(button).toBeEnabled();
    }
  });

  it("preserves an item after failed removal and permits retry", async () => {
    mocks.getMatterItems.mockResolvedValueOnce([items[0]]);

    mocks.removeMatterItem.mockRejectedValueOnce(new Error("Remove failed."));

    render(<MatterItems matterId="m1" />);

    fireEvent.click(
      await screen.findByRole("button", {
        name: "Remove Research answer",
      }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Remove failed.",
    );

    expect(
      screen.getByRole("link", {
        name: "Research answer",
      }),
    ).toHaveAttribute("href", items[0].href);

    fireEvent.click(
      screen.getByRole("button", {
        name: "Remove Research answer",
      }),
    );

    expect(
      await screen.findByText("Nothing saved in this matter yet."),
    ).toBeInTheDocument();

    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    expect(mocks.removeMatterItem).toHaveBeenCalledTimes(2);
  });
});
