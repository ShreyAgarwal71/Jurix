"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError, apiRequest } from "@/lib/api";
import {
  noSupport,
  type AvailableSource,
  type CannotAnswer,
} from "@/lib/cannot-answer";

import { AiWritten, Loading, PageHead } from "@/app/components/ui";
import { DisclaimerBanner } from "../../../../components/disclaimer-banner";
import { CannotAnswerPanel } from "../../../../components/cannot-answer-panel";
import { GlossaryText } from "../../../../components/glossary";
import { AnswerStyleLine } from "../../../../components/answer-style-line";
import {
  CheckedLine,
  RemovedList,
  type ValidationReport,
  type ValidationVersion,
} from "../../../../components/validation-report";
import { FeedbackRating } from "@/app/components/feedback-rating";
import type { Feedback } from "@/lib/feedback";
import type { AnswerStyle } from "@/lib/settings";

type SavedAnswer = {
  answer_id: string;
  my_feedback?: Feedback | null;
  query_id: string;
  retrieval_id: string;
  status: "answered" | "insufficient_support";
  word_count: number;
  answer_style?: AnswerStyle | null;
  longest_sentence_words?: number | null;
  sentences: {
    sentence_id: string;
    text: string;
    citations: {
      citation_number: number;
      source_id: string;
      citation: string;
    }[];
  }[];
  cannot_answer?: CannotAnswer | null;
  available_sources?: AvailableSource[];
  validation_report?: ValidationReport | null;
  validation_version?: ValidationVersion;
  case_treatment_notice: string;
};

export default function SavedAnswerPage() {
  const { answerId } = useParams<{ answerId: string }>();
  const { isLoaded, isSignedIn, userId } = useAuth();

  return (
    <div className="jx-read mx-auto">
      <PageHead
        crumbs={[{ href: "/research/history", label: "Past searches" }]}
        title="Saved research answer"
        description="The answer as it was saved. Open a marker's source to read the passage it came from."
        actions={
          <Link className="jx-btn jx-btn-ghost" href="/research/history">
            Back to Past searches
          </Link>
        }
      />
      <div className="jx-stack">
        <DisclaimerBanner />

        {!isLoaded ? (
          <Loading label="Loading…" />
        ) : !isSignedIn ? (
          <Link
            className="jx-btn jx-btn-primary self-start"
            href="/authentication/sign-in"
          >
            Sign in to see this answer
          </Link>
        ) : (
          <Saved key={`${userId}:${answerId}`} answerId={answerId} />
        )}
      </div>
    </div>
  );
}

function Saved({ answerId }: { answerId: string }) {
  const { getToken } = useAuth();

  const [answer, setAnswer] = useState<SavedAnswer | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const value: SavedAnswer = await apiRequest(
          `/answers/${encodeURIComponent(answerId)}`,
          await getToken(),
          { cache: "no-store" },
        );

        if (value.answer_id !== answerId) {
          throw new Error("Unable to read this saved answer.");
        }

        if (active) {
          setAnswer(value);
          setError(null);
        }
      } catch (value) {
        if (active) {
          setError(
            value instanceof Error
              ? value
              : new Error("Unable to load this answer. Try again."),
          );
        }
      }
    }

    void load();

    return () => {
      active = false;
    };
  }, [answerId, getToken, attempt]);

  if (error) {
    return (
      <div className="jx-callout jx-callout-danger">
        <div>
          <p role="alert" className="jx-callout-title">
            {error.message}
          </p>

          {error instanceof ApiError &&
          error.code === "terms_acceptance_required" ? (
            <Link href="/terms" className="jx-btn jx-btn-sm">
              Open the research terms
            </Link>
          ) : (
            <button
              type="button"
              className="jx-btn jx-btn-sm"
              onClick={() => {
                setError(null);
                setAttempt((value) => value + 1);
              }}
            >
              Try again
            </button>
          )}
        </div>
      </div>
    );
  }

  if (!answer) {
    return <Loading label="Loading the saved answer…" />;
  }

  return (
    <>
      {answer.status === "insufficient_support" ? (
        <CannotAnswerPanel
          outcome={answer.cannot_answer ?? noSupport()}
          queryId={answer.query_id}
          retrievalId={answer.retrieval_id}
          availableSources={answer.available_sources ?? []}
        />
      ) : (
        <AiWritten label="Answer (AI-written, every sentence cited)">
          <p className="jx-answer relative whitespace-pre-wrap">
            {answer.sentences.map((sentence) => (
              <span key={sentence.sentence_id}>
                <GlossaryText text={sentence.text} />
                {sentence.citations.map((citation) => (
                  <Link
                    key={citation.citation_number}
                    href={`/sources/${encodeURIComponent(
                      citation.source_id,
                    )}?retrieval_id=${encodeURIComponent(answer.retrieval_id)}`}
                    aria-label={`Source ${citation.citation_number}: ${citation.citation}`}
                    className="jx-marker"
                  >
                    [{citation.citation_number}]
                  </Link>
                ))}{" "}
              </span>
            ))}
          </p>
        </AiWritten>
      )}

      <CheckedLine
        report={answer.validation_report}
        version={answer.validation_version}
      />
      <AnswerStyleLine
        style={answer.answer_style}
        wordCount={answer.status === "answered" ? answer.word_count : null}
        longestSentenceWords={answer.longest_sentence_words}
      />
      <RemovedList report={answer.validation_report} />

      {answer.status === "answered" && answer.word_count > 0 && (
        <FeedbackRating
          targetType="answer"
          targetId={answer.answer_id}
          initial={answer.my_feedback}
        />
      )}
      <p className="jx-xs jx-muted">{answer.case_treatment_notice}</p>
    </>
  );
}
