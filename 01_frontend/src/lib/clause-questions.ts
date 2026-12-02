import { apiRequest } from "@/lib/api";
import type { CannotAnswer } from "@/lib/cannot-answer";
import type { Jurisdiction } from "@/lib/settings";
import type { ValidationReport } from "@/app/components/validation-report";
import type { Feedback } from "./feedback";

// Questions about one clause of a user's document (US-07-E, T-128): the client of
// POST /documents/{id}/clauses/{clause_id}/questions and GET /documents/{id}/questions.
// The types mirror 02_backend/app/schemas/clause_questions.py, which keeps the research
// answer's field names so that the page can show a clause answer with the same parts.

// One numbered citation of a sentence; the same number every time a passage is cited again.
export type ClauseCitation = {
  citation_number: number;
  source_id: string;
  validated: boolean;
  support_check?: "passed" | null;
  independent_check?: "passed" | null;
  citation: string;
  title: string;
};

export type ClauseAnswerSentence = {
  sentence_id: string;
  text: string;
  citations: ClauseCitation[];
};

// A passage the search found. The server sends more fields; the page uses these.
export type ClauseSourceHit = {
  source_id: string;
  citation: string;
  title: string;
  excerpt: string;
};

// One stored question and its answer. "answered" has at least one sentence; "no_answer" has
// none, word_count 0 and the cannot-answer object.
export type ClauseQuestion = {
  my_feedback?: Feedback | null;
  question_id: string;
  document_id: string;
  clause_id: string;
  question: string;
  jurisdiction: Jurisdiction;
  status: "answered" | "no_answer";
  sentences: ClauseAnswerSentence[];
  word_count: number;
  // Every clause question is finished by both citation checks.
  validation_version: "two_check_v1";
  // Null only when no source passed the relevance gate, so the model was never asked.
  validation_report: ValidationReport | null;
  advice_check: "not_flagged" | null;
  cannot_answer: CannotAnswer | null;
  available_sources: ClauseSourceHit[];
  created_at: string;
  case_treatment_notice: string;
};

// Every question asked about the document's clauses, newest first.
export async function listClauseQuestions(
  token: string | null,
  documentId: string,
): Promise<ClauseQuestion[]> {
  const body = await apiRequest(
    `/documents/${encodeURIComponent(documentId)}/questions`,
    token,
  );
  return body.questions;
}

// Asks one question about one clause. The server answers 201 with the finished, stored
// question, so this one request can take as long as the whole answer takes.
export function askClauseQuestion(
  token: string | null,
  documentId: string,
  clauseId: string,
  question: string,
  jurisdiction: Jurisdiction,
): Promise<ClauseQuestion> {
  return apiRequest(
    `/documents/${encodeURIComponent(documentId)}/clauses/${encodeURIComponent(clauseId)}/questions`,
    token,
    { method: "POST", body: JSON.stringify({ question, jurisdiction }) },
  );
}
