"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, apiRequest } from "@/lib/api";
import { FEEDBACK_REASONS, type AdminFeedback } from "@/lib/feedback";
import { ErrorNotice } from "../../components/error-notice";
import { Loading, PageHead } from "../../components/ui";

export default function FeedbackPage() {
  const { isLoaded, isSignedIn, userId } = useAuth();

  return (
    <>
      <PageHead
        title="Feedback"
        description="Ratings of answers and clause explanations, including the latest 50 submissions."
      />

      {!isLoaded ? (
        <Loading label="Loading…" />
      ) : !isSignedIn ? (
        <Link href="/authentication/sign-in" className="jx-btn">
          Sign in
        </Link>
      ) : (
        <FeedbackList key={userId} />
      )}
    </>
  );
}

function FeedbackList() {
  const { getToken } = useAuth();
  const [data, setData] = useState<AdminFeedback | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const token = await getToken();

        if (!active) return;

        const result = await apiRequest("/admin/feedback", token, {
          cache: "no-store",
        });

        if (active) {
          setData(result);
        }
      } catch (value) {
        if (active) {
          setError(value);
        }
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [getToken, attempt]);

  if (error instanceof ApiError && error.code === "admin_required") {
    return (
      <p role="alert">
        Administrator access is required. Return to a page available to your
        account.
      </p>
    );
  }

  if (error) {
    return (
      <ErrorNotice
        error={error}
        onRetry={() => {
          setError(null);
          setAttempt((value) => value + 1);
        }}
      />
    );
  }

  if (!data) {
    return <Loading label="Loading feedback…" />;
  }

  return (
    <div className="jx-stack">
      <section className="jx-card jx-stack-sm" aria-label="Rating totals">
        <h2>Rating totals</h2>

        {Object.entries(data.totals).map(([type, total]) => (
          <p key={type}>
            {type === "answer" ? "Answers" : "Explanations"}: {total.up} up ·{" "}
            {total.down} down
          </p>
        ))}
      </section>

      <section className="jx-card jx-stack-sm" aria-label="Reasons">
        <h2>Reasons</h2>

        {Object.entries(FEEDBACK_REASONS).map(([reason, label]) => (
          <p key={reason}>
            {label}:{" "}
            {data.reason_counts[reason as keyof typeof FEEDBACK_REASONS]}
          </p>
        ))}
      </section>

      <section className="jx-stack-sm" aria-label="Latest ratings">
        <h2>Latest ratings</h2>

        {data.latest.length === 0 ? (
          <p>No feedback has been submitted yet.</p>
        ) : (
          <ol className="jx-stack-sm">
            {data.latest.map((item) => (
              <li key={item.feedback_id} className="jx-card jx-stack-sm">
                <p>
                  <time dateTime={item.updated_at}>
                    {new Date(item.updated_at).toLocaleString()}
                  </time>{" "}
                  · {item.rating === "up" ? "Thumbs up" : "Thumbs down"}
                </p>

                <Link
                  href={`/admin/feedback/${encodeURIComponent(
                    item.feedback_id,
                  )}`}
                  className="jx-link"
                >
                  {item.target.kind === "research_answer"
                    ? `Answer ${item.target_id}`
                    : `${item.target.document_title} · Clause ${
                        item.target.clause_position
                      } · ${
                        item.target.kind === "explanation"
                          ? "Explanation"
                          : "Answer"
                      }`}
                </Link>

                {item.reason && <p>{FEEDBACK_REASONS[item.reason]}</p>}

                {item.comment && (
                  <p className="whitespace-pre-wrap break-words">
                    {item.comment}
                  </p>
                )}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
