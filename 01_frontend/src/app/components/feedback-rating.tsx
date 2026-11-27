"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useRef, useState } from "react";
import {
  FEEDBACK_REASONS,
  saveFeedback,
  type Feedback,
  type FeedbackReason,
} from "@/lib/feedback";
import { ErrorNotice } from "./error-notice";

type Props = {
  targetType: Feedback["target_type"];
  targetId: string;
  initial?: Feedback | null;
};

export function FeedbackRating(props: Props) {
  const { isLoaded, isSignedIn, userId } = useAuth();

  if (!isLoaded || !isSignedIn || !props.targetId) {
    return null;
  }

  return (
    <Rating
      key={`${userId}:${props.targetType}:${props.targetId}`}
      {...props}
    />
  );
}

function Rating({ targetType, targetId, initial }: Props) {
  const { getToken } = useAuth();
  const [rating, setRating] = useState<Feedback | null>(initial ?? null);
  const [form, setForm] = useState(false);
  const [reason, setReason] = useState<FeedbackReason | "">(
    initial?.reason ?? "",
  );
  const [comment, setComment] = useState(initial?.comment ?? "");
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const working = useRef(false);
  const mounted = useRef(false);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
    };
  }, []);

  // Count Unicode code points, matching the backend's character limit.
  const length = Array.from(comment.trim()).length;

  async function submit(choice: "up" | "down") {
    if (working.current || (choice === "down" && (!reason || length > 500))) {
      return;
    }

    working.current = true;
    setBusy(true);
    setError(null);
    setSent(false);

    try {
      const token = await getToken();

      if (!mounted.current) return;

      const stored = await saveFeedback(token, {
        target_type: targetType,
        target_id: targetId,
        rating: choice,
        reason: choice === "down" ? (reason as FeedbackReason) : null,
        comment: choice === "down" ? comment.trim() || null : null,
      });

      if (!mounted.current) return;

      setRating(stored);
      setReason(stored.reason ?? "");
      setComment(stored.comment ?? "");
      setForm(false);
      setSent(true);
    } catch (value) {
      if (mounted.current) {
        setError(
          value instanceof Error
            ? value
            : new Error("Your feedback could not be saved. Try again."),
        );
      }
    } finally {
      working.current = false;

      if (mounted.current) {
        setBusy(false);
      }
    }
  }

  return (
    <section aria-label="Rate this response" className="jx-stack-sm">
      <p className="jx-small">Was this helpful?</p>

      <div className="jx-actions">
        <button
          type="button"
          className={`jx-btn jx-btn-sm ${
            rating?.rating === "up" ? "jx-btn-primary" : ""
          }`}
          aria-label="Thumbs up"
          aria-pressed={rating?.rating === "up"}
          disabled={busy}
          onClick={() => void submit("up")}
        >
          <span aria-hidden="true">👍</span> Helpful
        </button>

        <button
          type="button"
          className={`jx-btn jx-btn-sm ${
            rating?.rating === "down" ? "jx-btn-primary" : ""
          }`}
          aria-label="Thumbs down"
          aria-pressed={rating?.rating === "down"}
          disabled={busy}
          onClick={() => {
            setForm(true);
            setSent(false);
            setError(null);
          }}
        >
          <span aria-hidden="true">👎</span> Needs improvement
        </button>
      </div>

      {form && (
        <form
          className="jx-stack-sm"
          onSubmit={(event) => {
            event.preventDefault();
            void submit("down");
          }}
        >
          <label className="jx-field">
            <span className="jx-label">Reason</span>

            <select
              className="jx-select"
              required
              value={reason}
              disabled={busy}
              onChange={(event) =>
                setReason(event.target.value as FeedbackReason | "")
              }
            >
              <option value="">Choose a reason</option>

              {Object.entries(FEEDBACK_REASONS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>

          <label className="jx-field">
            <span className="jx-label">Comment (optional)</span>

            <textarea
              className="jx-textarea"
              value={comment}
              disabled={busy}
              aria-invalid={length > 500 || undefined}
              onChange={(event) => setComment(event.target.value)}
              rows={3}
            />

            <span className="jx-hint">{length}/500 characters</span>
          </label>

          {length > 500 && (
            <p role="alert" className="jx-error-text">
              Comment must be at most 500 characters.
            </p>
          )}

          <div className="jx-actions">
            <button
              type="button"
              className="jx-btn jx-btn-sm"
              disabled={busy}
              onClick={() => setForm(false)}
            >
              Cancel
            </button>

            <button
              type="submit"
              className="jx-btn jx-btn-sm jx-btn-primary"
              disabled={busy || !reason || length > 500}
            >
              {busy ? "Sending…" : "Send feedback"}
            </button>
          </div>
        </form>
      )}

      {sent && <p role="status">Thanks for the feedback</p>}

      <ErrorNotice error={error} />
    </section>
  );
}
