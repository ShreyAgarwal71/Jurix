"use client";

import { useAuth } from "@clerk/nextjs";
import { useParams } from "next/navigation";
import Link from "next/link";
import { useEffect, useState } from "react";
import { apiRequest } from "@/lib/api";
import {
  AnswerSentences,
  type AnswerSentence,
} from "../../../components/answer-sentences";
import {
  CheckedLine,
  RemovedList,
  type ValidationReport,
  type ValidationVersion,
} from "../../../components/validation-report";
import { ErrorNotice } from "../../../components/error-notice";
import { Loading, PageHead } from "../../../components/ui";

type Preview = {
  target: {
    kind: string;
    document_title?: string;
    clause_position?: number;
  };
  content: {
    text?: string;
    sentences?: AnswerSentence[];
    word_count: number;
    advice_check?: string | null;
    available_sources?: {
      source_id: string;
      excerpt?: string;
    }[];
    validation_report?: ValidationReport | null;
    validation_version?: ValidationVersion;
  };
};

export default function FeedbackTargetPage() {
  const { feedbackId } = useParams<{
    feedbackId: string;
  }>();
  const { isLoaded, isSignedIn, userId } = useAuth();

  return (
    <>
      <PageHead
        title="Rated response"
        description="Read-only preview of the response associated with this feedback."
      />

      <Link href="/admin/feedback" className="jx-link">
        Back to feedback
      </Link>

      {!isLoaded ? (
        <Loading label="Loading…" />
      ) : !isSignedIn ? (
        <Link href="/authentication/sign-in">Sign in</Link>
      ) : (
        <PreviewContent key={`${userId}:${feedbackId}`} id={feedbackId} />
      )}
    </>
  );
}

function PreviewContent({ id }: { id: string }) {
  const { getToken } = useAuth();
  const [data, setData] = useState<Preview | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;

    async function load() {
      try {
        const token = await getToken();

        if (!active) return;

        const value = await apiRequest(
          `/admin/feedback/${encodeURIComponent(id)}/target`,
          token,
          { cache: "no-store" },
        );

        if (active) {
          setData(value);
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
  }, [id, getToken, attempt]);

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
    return <Loading label="Loading rated response…" />;
  }

  const content = data.content;

  return (
    <section className="jx-card jx-stack">
      {data.target.document_title && (
        <h2>
          {data.target.document_title} · Clause {data.target.clause_position}
        </h2>
      )}

      {content.text ? (
        <p className="whitespace-pre-wrap">{content.text}</p>
      ) : (
        <AnswerSentences
          sentences={content.sentences ?? []}
          sources={content.available_sources ?? []}
          hrefFor={(sourceId) => `/sources/${encodeURIComponent(sourceId)}`}
        />
      )}

      <p>{content.word_count} words</p>

      {content.advice_check === "not_flagged" && (
        <p>✓ Advice check: not flagged</p>
      )}

      {content.sentences && (
        <>
          <CheckedLine
            report={content.validation_report}
            version={content.validation_version}
          />

          <RemovedList report={content.validation_report} />
        </>
      )}
    </section>
  );
}
