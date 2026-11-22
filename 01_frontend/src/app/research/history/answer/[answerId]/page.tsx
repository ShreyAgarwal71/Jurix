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

import { DisclaimerBanner } from "../../../../components/disclaimer-banner";
import { CannotAnswerPanel } from "../../../../components/cannot-answer-panel";
import {
  CheckedLine,
  RemovedList,
  type ValidationReport,
  type ValidationVersion,
} from "../../../../components/validation-report";

type SavedAnswer = {
  answer_id: string;
  query_id: string;
  retrieval_id: string;
  status: "answered" | "insufficient_support";
  word_count: number;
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
    <main className="mx-auto w-full max-w-3xl space-y-6 px-6 py-10">
      <h1 className="text-3xl font-bold">Saved research answer</h1>

      <DisclaimerBanner />

      <Link className="underline" href="/research/history">
        Back to Past searches
      </Link>

      {!isLoaded ? (
        <p role="status">Loading…</p>
      ) : !isSignedIn ? (
        <Link className="underline" href="/authentication/sign-in">
          Sign in to see this answer
        </Link>
      ) : (
        <Saved key={`${userId}:${answerId}`} answerId={answerId} />
      )}
    </main>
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
      <div className="space-y-3">
        <p role="alert">{error.message}</p>

        {error instanceof ApiError &&
        error.code === "terms_acceptance_required" ? (
          <Link href="/terms" className="underline">
            Open the research terms
          </Link>
        ) : (
          <button
            type="button"
            className="rounded border px-4 py-2"
            onClick={() => {
              setError(null);
              setAttempt((value) => value + 1);
            }}
          >
            Try again
          </button>
        )}
      </div>
    );
  }

  if (!answer) {
    return <p role="status">Loading the saved answer…</p>;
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
        <p className="whitespace-pre-wrap text-lg leading-relaxed">
          {answer.sentences.map((sentence) => (
            <span key={sentence.sentence_id}>
              {sentence.text}
              {sentence.citations.map((citation) => (
                <Link
                  key={citation.citation_number}
                  href={`/sources/${encodeURIComponent(
                    citation.source_id,
                  )}?retrieval_id=${encodeURIComponent(answer.retrieval_id)}`}
                  aria-label={`Source ${citation.citation_number}: ${citation.citation}`}
                  className="ml-1 align-super text-sm underline"
                >
                  [{citation.citation_number}]
                </Link>
              ))}{" "}
            </span>
          ))}
        </p>
      )}

      <p className="text-sm">{answer.word_count} words</p>

      <CheckedLine
        report={answer.validation_report}
        version={answer.validation_version}
      />
      <RemovedList report={answer.validation_report} />

      <p className="text-sm">{answer.case_treatment_notice}</p>
    </>
  );
}
