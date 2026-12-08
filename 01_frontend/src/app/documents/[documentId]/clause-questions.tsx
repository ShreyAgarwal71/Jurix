"use client";

import { useAuth } from "@clerk/nextjs";
import { useEffect, useId, useRef, useState } from "react";

import { AnswerSentences } from "@/app/components/answer-sentences";
import {
  Button,
  ErrorMessage,
  Field,
  Select,
  Textarea,
  TextLink,
} from "@/app/components/ui";
import { CheckedLine, RemovedList } from "@/app/components/validation-report";
import { ErrorNotice } from "@/app/components/error-notice";
import {
  askClauseQuestion,
  listClauseQuestions,
  type ClauseCitation,
  type ClauseQuestion,
} from "@/lib/clause-questions";
import type { Clause } from "@/lib/documents";
import { JURISDICTIONS } from "@/lib/matters"; // the app's labels of the two scopes
import { getSettings, type Jurisdiction } from "@/lib/settings";
import { sourceHref } from "@/lib/sources";
import { FeedbackRating } from "@/app/components/feedback-rating";

// "Ask about this clause" on the document page (US-07-E, T-128): a question box under each
// clause, the answer with the clause quoted above it, and the clause's earlier questions.
// The endpoints are POST /documents/{id}/clauses/{clause_id}/questions and
// GET /documents/{id}/questions (02_backend/app/routers/clause_questions.py).

// The server's limits on a question, counted in code points after trimming
// (QUESTION_MIN_CHARACTERS and QUESTION_MAX_CHARACTERS in app/schemas/clause_questions.py).
const QUESTION_MIN_CHARACTERS = 5;
const QUESTION_MAX_CHARACTERS = 500;
// "5 to 500 characters": the form's hint and its message name the limits from the constants.
const QUESTION_LIMITS = `${QUESTION_MIN_CHARACTERS} to ${QUESTION_MAX_CHARACTERS} characters`;

// The quoted clause is cut where the clause list cuts it.
const CLAUSE_QUOTE_LIMIT = 1500;

const ASK_FAILED = "Unable to answer this question. Try again.";

export type ClauseQuestionsState = {
  questions: ClauseQuestion[]; // every question of the document, newest first
  loadFailed: boolean;
  retryLoad: () => void;
  defaultJurisdiction: Jurisdiction | ""; // "" until Settings answers, or when it fails
  pendingClauses: string[]; // the clauses with a request under way
  askErrors: Record<string, unknown>; // the last failed request's error, by clause, for ErrorNotice
  ask: (clauseId: string, question: string, jurisdiction: Jurisdiction) => void;
};

// `list` with the questions of `extra` that it lacks put first. Two cases use it: a newly
// asked question goes first unless a re-read list already holds it, and a list read while a
// question was being asked keeps, first, the question this page added and the reply lacks.
function withMissing(list: ClauseQuestion[], extra: ClauseQuestion[]) {
  const listedIds = new Set(list.map((question) => question.question_id));
  const missing = extra.filter(
    (question) => !listedIds.has(question.question_id),
  );
  return [...missing, ...list];
}

function withoutKey(record: Record<string, unknown>, key: string) {
  const rest = { ...record };
  delete rest[key];
  return rest;
}

// The state of every clause's questions, held by ClauseList. ClauseList stays on screen when
// the clause cards leave it ("Full text", "Flagged clauses only"), so a request under way and
// its answer survive that here. Like ClassificationControls, it uses getToken alone.
export function useClauseQuestions(documentId: string): ClauseQuestionsState {
  const { getToken } = useAuth();
  const [questions, setQuestions] = useState<ClauseQuestion[]>([]);
  const [loadFailed, setLoadFailed] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0); // a new value reads the list again
  const [defaultJurisdiction, setDefaultJurisdiction] = useState<
    Jurisdiction | ""
  >("");
  const [pendingClauses, setPendingClauses] = useState<string[]>([]);
  const [askErrors, setAskErrors] = useState<Record<string, unknown>>({});

  // The clauses with a request under way, set before the first await: every POST runs the
  // whole model work again, so a second click must send nothing. State alone would only
  // block it after the next render.
  const asking = useRef(new Set<string>());

  useEffect(() => {
    let live = true;

    async function load() {
      try {
        const loaded = await listClauseQuestions(await getToken(), documentId);
        if (!live) return;

        setQuestions((current) => withMissing(loaded, current));
        setLoadFailed(false);
      } catch {
        if (live) setLoadFailed(true);
      }
    }

    void load();

    return () => {
      live = false;
    };
  }, [documentId, getToken, loadAttempt]);

  // The Settings default; a failure only leaves the jurisdiction unchosen.
  useEffect(() => {
    let live = true;

    async function loadDefault() {
      try {
        const settings = await getSettings(await getToken());
        if (live) setDefaultJurisdiction(settings.default_jurisdiction ?? "");
      } catch {
        // The form still works: the user chooses a jurisdiction.
      }
    }

    void loadDefault();

    return () => {
      live = false;
    };
  }, [getToken]);

  function retryLoad() {
    setLoadFailed(false);
    setLoadAttempt((attempt) => attempt + 1);
  }

  async function ask(
    clauseId: string,
    question: string,
    jurisdiction: Jurisdiction,
  ) {
    if (asking.current.has(clauseId)) return;

    asking.current.add(clauseId);
    setPendingClauses((pending) => [...pending, clauseId]);
    setAskErrors((errors) => withoutKey(errors, clauseId));

    try {
      const asked = await askClauseQuestion(
        await getToken(),
        documentId,
        clauseId,
        question,
        jurisdiction,
      );
      setQuestions((current) => withMissing(current, [asked]));
    } catch (error) {
      // The error itself, so that ErrorNotice shows its code and request id under the message.
      setAskErrors((errors) => ({
        ...errors,
        [clauseId]: error instanceof Error ? error : ASK_FAILED,
      }));
      // A proxy can cut a long request that the server still finished and stored.
      setLoadAttempt((attempt) => attempt + 1);
    } finally {
      asking.current.delete(clauseId);
      setPendingClauses((pending) => pending.filter((id) => id !== clauseId));
    }
  }

  return {
    questions,
    loadFailed,
    retryLoad,
    defaultJurisdiction,
    pendingClauses,
    askErrors,
    ask: (clauseId, question, jurisdiction) =>
      void ask(clauseId, question, jurisdiction),
  };
}

// A reason the form cannot be sent, and the control it is about.
type FormProblem = { field: "question" | "jurisdiction"; message: string };

// What is wrong with the form before it is sent, or null when it can be sent. The question
// is counted in code points, as the server counts it.
function formProblem(
  question: string,
  jurisdiction: Jurisdiction | "",
): FormProblem | null {
  const length = Array.from(question.trim()).length;

  if (length < QUESTION_MIN_CHARACTERS || length > QUESTION_MAX_CHARACTERS) {
    return {
      field: "question",
      message: `Write a question of ${QUESTION_LIMITS}. Yours has ${length}.`,
    };
  }
  if (!jurisdiction) {
    return { field: "jurisdiction", message: "Choose a jurisdiction first." };
  }
  return null;
}

// One clause's question box, its waiting line and errors, and its questions, newest first.
export function ClauseQuestions({
  clause,
  state,
}: {
  clause: Clause;
  state: ClauseQuestionsState;
}) {
  const [question, setQuestion] = useState("");
  // null until the user picks, so that a Settings default arriving late never replaces a pick.
  const [picked, setPicked] = useState<Jurisdiction | "" | null>(null);
  const [problem, setProblem] = useState<FormProblem | null>(null);

  const questionId = useId();
  const jurisdictionId = useId();
  const problemId = useId();

  const jurisdiction = picked ?? state.defaultJurisdiction;
  const pending = state.pendingClauses.includes(clause.clause_id);
  const askError = state.askErrors[clause.clause_id];
  const asked = state.questions.filter(
    (listed) => listed.clause_id === clause.clause_id,
  );

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();

    const found = formProblem(question, jurisdiction);
    setProblem(found);
    // formProblem already refused an empty jurisdiction; the second check only tells TypeScript.
    if (found || !jurisdiction) return;

    state.ask(clause.clause_id, question.trim(), jurisdiction);
  }

  // The control the form's message is about names it, since Field alone does not announce it.
  function describedBy(field: FormProblem["field"]) {
    const invalid = problem?.field === field;
    return {
      "aria-invalid": invalid || undefined,
      "aria-describedby": invalid ? problemId : undefined,
    };
  }

  return (
    <div className="jx-stack">
      <details>
        <summary className="jx-label cursor-pointer">
          Ask about this clause
        </summary>

        <form onSubmit={submit} noValidate className="jx-stack">
          <Field id={questionId} label="Your question" hint={QUESTION_LIMITS}>
            <Textarea
              id={questionId}
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              {...describedBy("question")}
            />
          </Field>

          <Field id={jurisdictionId} label="Jurisdiction">
            <Select
              id={jurisdictionId}
              value={jurisdiction}
              onChange={(event) =>
                setPicked(event.target.value as Jurisdiction | "")
              }
              {...describedBy("jurisdiction")}
            >
              <option value="">Choose a jurisdiction</option>
              <option value="US-IN">{JURISDICTIONS["US-IN"]}</option>
              <option value="US-FED">{JURISDICTIONS["US-FED"]}</option>
            </Select>
          </Field>

          {problem && (
            <p id={problemId} role="alert" className="jx-error-text">
              {problem.message}
            </p>
          )}

          <Button variant="primary" type="submit" disabled={pending}>
            {pending ? "Checking the law…" : "Ask"}
          </Button>
        </form>
      </details>

      {/* Outside the <details>, so that a closed box after "Full text" still shows them. */}
      {pending && (
        <p role="status">
          Jurix is searching the law and checking every sentence. This can take
          a minute when the shared AI service is busy.
        </p>
      )}

      {/* No onRetry: the form's "Ask" button is the retry. */}
      <ErrorNotice error={askError} />

      {state.loadFailed && (
        <ErrorMessage
          message="Your earlier questions could not be loaded."
          onRetry={state.retryLoad}
        />
      )}

      {asked.length > 0 && (
        <section className="jx-stack">
          <h4>Questions about this clause ({asked.length})</h4>

          <ol className="jx-stack">
            {asked.map((listed) => (
              <li key={listed.question_id}>
                <ClauseAnswer
                  question={listed}
                  clause={clause}
                  pending={pending}
                  onAskAgain={(scope) =>
                    state.ask(clause.clause_id, listed.question, scope)
                  }
                />
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

// "November 16, 2026 at 3:05 PM": the date long and the time short, so that two questions of
// one day read in order.
function askedAt(createdAt: string) {
  return new Date(createdAt).toLocaleString(undefined, {
    dateStyle: "long",
    timeStyle: "short",
  });
}

function quotedClause(text: string) {
  const characters = Array.from(text);
  return characters.length > CLAUSE_QUOTE_LIMIT
    ? `${characters.slice(0, CLAUSE_QUOTE_LIMIT).join("")}…`
    : text;
}

// Each cited passage once, by its number, in the order the answer first cites it.
function citedSources(question: ClauseQuestion) {
  const byNumber = new Map<number, ClauseCitation>();

  for (const sentence of question.sentences) {
    for (const citation of sentence.citations) {
      if (!byNumber.has(citation.citation_number)) {
        byNumber.set(citation.citation_number, citation);
      }
    }
  }

  return [...byNumber.values()];
}

// One stored question: the question, when and where it was asked, the clause quoted, then
// the answer or the reason there is none.
export function ClauseAnswer({
  question,
  clause,
  pending,
  onAskAgain,
}: {
  question: ClauseQuestion;
  clause: Clause;
  pending: boolean;
  onAskAgain: (jurisdiction: Jurisdiction) => void;
}) {
  const cannotAnswer = question.cannot_answer;
  // The wider scope the server suggests when it could not answer in the federal scope.
  const suggested = cannotAnswer?.suggested_jurisdiction;
  // Every link to a source names the question that cited it and its document.
  const hrefFor = (sourceId: string) =>
    sourceHref(sourceId, {
      questionId: question.question_id,
      documentId: question.document_id,
      cited: true,
    });

  return (
    <div id={`question-${question.question_id}`} className="jx-stack">
      <p className="jx-label">“{question.question}”</p>
      <p className="jx-small">
        Asked {askedAt(question.created_at)} ·{" "}
        {JURISDICTIONS[question.jurisdiction]}
      </p>

      <blockquote className="jx-quote">
        <p className="jx-quote-head">The clause</p>
        <p className="whitespace-pre-wrap break-words">
          {quotedClause(clause.text)}
        </p>
      </blockquote>

      {question.status === "answered" ? (
        <div className="jx-ai space-y-3">
          <span className="jx-ai-tag">Answer (AI-written)</span>
          {/* The question's stored hits hold each cited passage for its marker's popover. */}
          <AnswerSentences
            sentences={question.sentences}
            sources={question.available_sources}
            hrefFor={hrefFor}
          />
          <p className="jx-small">{question.word_count} words</p>
          {question.advice_check === "not_flagged" && (
            <p className="jx-small">✓ Advice check: not flagged</p>
          )}
          <CheckedLine
            report={question.validation_report}
            version={question.validation_version}
          />
          <RemovedList report={question.validation_report} />
          <FeedbackRating
            targetType="answer"
            targetId={question.question_id}
            initial={question.my_feedback}
          />

          <ol>
            {citedSources(question).map((citation) => (
              <li key={citation.citation_number}>
                <TextLink href={hrefFor(citation.source_id)}>
                  {citation.citation}
                </TextLink>{" "}
                · {citation.title}
              </li>
            ))}
          </ol>

          <p className="jx-small">{question.case_treatment_notice}</p>
        </div>
      ) : (
        // No partial answer (criterion 43): no sentence and no removed draft sentences.
        <div className="jx-stack-sm">
          <p role="status">{cannotAnswer?.message}</p>
          <p className="jx-small">{cannotAnswer?.reason}</p>
          {question.validation_report && (
            <CheckedLine
              report={question.validation_report}
              version={question.validation_version}
            />
          )}
          {cannotAnswer?.actions.includes("broaden_scope") && suggested && (
            <Button disabled={pending} onClick={() => onAskAgain(suggested)}>
              {`Ask again in ${JURISDICTIONS[suggested]}`}
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
