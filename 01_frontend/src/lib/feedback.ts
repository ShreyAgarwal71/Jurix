import { apiRequest } from "./api";

export const FEEDBACK_REASONS = {
  wrong_or_outdated_law: "Wrong or outdated law",
  hard_to_understand: "Hard to understand",
  missing_something_important: "Missing something important",
  not_about_my_situation: "Not about my situation",
  other: "Other",
} as const;

export type FeedbackReason = keyof typeof FEEDBACK_REASONS;

export type Feedback = {
  feedback_id: string;
  target_type: "answer" | "explanation";
  target_id: string;
  rating: "up" | "down";
  reason: FeedbackReason | null;
  comment: string | null;
  created_at: string;
  updated_at: string;
};

export type FeedbackInput = Pick<
  Feedback,
  "target_type" | "target_id" | "rating" | "reason" | "comment"
>;

// Shared with the T-154 admin page.
export type AdminFeedback = {
  totals: Record<
    Feedback["target_type"],
    { up: number; down: number }
  >;
  reason_counts: Record<FeedbackReason, number>;
  latest: (Feedback & {
    target: {
      kind: "research_answer" | "clause_answer" | "explanation";
      document_title?: string;
      clause_position?: number;
    };
    open_target: {
      kind: "answer" | "document";
      resource_id: string;
      clause_id?: string;
      question_id?: string | null;
    };
  })[];
};

export function saveFeedback(
  token: string | null,
  input: FeedbackInput,
): Promise<Feedback> {
  return apiRequest("/feedback", token, {
    method: "POST",
    body: JSON.stringify(input),
  });
}