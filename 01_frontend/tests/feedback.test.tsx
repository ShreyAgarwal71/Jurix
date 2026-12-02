import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FeedbackRating } from "../src/app/components/feedback-rating";
import FeedbackPage from "../src/app/admin/feedback/page";
import { ApiError } from "../src/lib/api";
import type { Feedback } from "../src/lib/feedback";

const mocks = vi.hoisted(() => ({
  api: vi.fn(),
  token: vi.fn(async () => "token"),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    userId: "owner",
    getToken: mocks.token,
  }),
}));

vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));

vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  apiRequest: mocks.api,
}));

const saved: Feedback = {
  feedback_id: "f1",
  target_type: "answer",
  target_id: "a1",
  rating: "up",
  reason: null,
  comment: null,
  created_at: "2026-11-27T12:00:00Z",
  updated_at: "2026-11-27T12:00:00Z",
};

afterEach(cleanup);

beforeEach(() => {
  vi.clearAllMocks();

  mocks.api.mockImplementation(
    async (_path: string, _token: string, options?: RequestInit) => ({
      ...saved,
      ...JSON.parse((options?.body as string) || "{}"),
    }),
  );
});

it("highlights stored feedback on reload without making another request", () => {
  render(<FeedbackRating targetType="answer" targetId="a1" initial={saved} />);

  const up = screen.getByRole("button", {
    name: "Thumbs up",
  });

  expect(up).toHaveAttribute("aria-pressed", "true");
  expect(up).toHaveClass("jx-btn-primary");
  expect(mocks.api).not.toHaveBeenCalled();
});

it("saves thumbs up immediately and displays its confirmation", async () => {
  render(<FeedbackRating targetType="answer" targetId="a1" />);

  fireEvent.click(screen.getByRole("button", { name: "Thumbs up" }));

  await screen.findByText("Thanks for the feedback");

  expect(mocks.api).toHaveBeenCalledWith("/feedback", "token", {
    method: "POST",
    body: JSON.stringify({
      target_type: "answer",
      target_id: "a1",
      rating: "up",
      reason: null,
      comment: null,
    }),
  });
});

it("requires a reason and counts Unicode characters correctly", async () => {
  render(<FeedbackRating targetType="explanation" targetId="e1" />);

  fireEvent.click(screen.getByRole("button", { name: "Thumbs down" }));

  const send = screen.getByRole("button", {
    name: "Send feedback",
  });

  expect(send).toBeDisabled();

  expect(
    screen.getAllByRole("option").map((option) => option.textContent),
  ).toEqual([
    "Choose a reason",
    "Wrong or outdated law",
    "Hard to understand",
    "Missing something important",
    "Not about my situation",
    "Other",
  ]);

  fireEvent.change(screen.getByLabelText("Reason"), {
    target: { value: "other" },
  });

  fireEvent.change(screen.getByLabelText(/Comment/), {
    target: { value: "🏠".repeat(501) },
  });

  expect(send).toBeDisabled();

  fireEvent.change(screen.getByLabelText(/Comment/), {
    target: { value: "🏠".repeat(500) },
  });

  expect(send).toBeEnabled();
  fireEvent.click(send);

  await screen.findByText("Thanks for the feedback");

  expect(screen.getByRole("button", { name: "Thumbs down" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

it("cancels a down-rating draft without sending feedback", () => {
  render(<FeedbackRating targetType="answer" targetId="a1" />);

  fireEvent.click(screen.getByRole("button", { name: "Thumbs down" }));
  fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

  expect(mocks.api).not.toHaveBeenCalled();
  expect(screen.queryByRole("combobox")).toBeNull();
});

it("keeps the previous vote when saving fails", async () => {
  mocks.api.mockRejectedValue(new ApiError("Feedback unavailable", 503));

  render(<FeedbackRating targetType="answer" targetId="a1" initial={saved} />);

  fireEvent.click(screen.getByRole("button", { name: "Thumbs down" }));
  fireEvent.change(screen.getByLabelText("Reason"), {
    target: { value: "other" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));

  await screen.findByText("Feedback unavailable");

  expect(screen.getByRole("button", { name: "Thumbs up" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  expect(screen.queryByText("Thanks for the feedback")).toBeNull();
});

it("shows the admin totals, reason counts and a working admin target link", async () => {
  mocks.api.mockResolvedValue({
    totals: {
      answer: { up: 1, down: 0 },
      explanation: { up: 0, down: 1 },
    },
    reason_counts: {
      wrong_or_outdated_law: 0,
      hard_to_understand: 0,
      missing_something_important: 0,
      not_about_my_situation: 0,
      other: 1,
    },
    latest: [
      {
        ...saved,
        target_type: "explanation",
        rating: "down",
        reason: "other",
        comment: "Explain more",
        target: {
          kind: "explanation",
          document_title: "My lease",
          clause_position: 2,
        },
        open_target: {
          kind: "document",
          resource_id: "d1",
        },
      },
    ],
  });

  render(<FeedbackPage />);

  await screen.findByText("My lease · Clause 2 · Explanation");

  expect(
    screen.getByRole("link", {
      name: "My lease · Clause 2 · Explanation",
    }),
  ).toHaveAttribute("href", "/admin/feedback/f1");

  expect(screen.getByText("Answers: 1 up · 0 down")).toBeVisible();

  expect(screen.getByText("Hard to understand: 0")).toBeVisible();
});

it("shows the admin message for a non-admin", async () => {
  mocks.api.mockRejectedValue(new ApiError("Forbidden", 403, "admin_required"));

  render(<FeedbackPage />);

  await waitFor(() =>
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Administrator access is required",
    ),
  );
});

it("replaces a down vote with up without sending the old reason or comment", async () => {
  render(
    <FeedbackRating
      targetType="answer"
      targetId="a1"
      initial={{
        ...saved,
        rating: "down",
        reason: "other",
        comment: "Earlier comment",
      }}
    />,
  );

  expect(screen.getByRole("button", { name: "Thumbs down" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  fireEvent.click(screen.getByRole("button", { name: "Thumbs up" }));

  await screen.findByText("Thanks for the feedback");

  expect(screen.getByRole("button", { name: "Thumbs up" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  expect(screen.getByRole("button", { name: "Thumbs down" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );

  const body = JSON.parse(mocks.api.mock.calls[0][2].body);

  expect(body).toMatchObject({
    rating: "up",
    reason: null,
    comment: null,
  });
});
