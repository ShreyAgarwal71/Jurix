// The validation report of an answer (03_documents/05 API Contract.md, section 16): the
// "Checked" line under the answer and the list of what the checks removed. The answer page shows
// both, and the evaluation page reuses them.

// The types mirror 02_backend/app/schemas/generation.py.

// Why a sentence was removed: a code, the fixed message the server writes for it, and, for
// independent_check_failed, the parts of the sentence the second check found unstated.
export type RemovalReason = {
  code: string;
  source_id: string | null;
  message: string;
  unstated: string[];
};

// A draft sentence that is not in the answer, with the reasons it was removed.
export type RemovedSentence = {
  sentence_id: string; // "sent_3": its place among the draft's sentences
  text: string;
  reasons: RemovalReason[];
};

// A citation dropped from a sentence, whether the sentence was kept or removed.
export type RemovedCitation = {
  sentence_id: string;
  source_id: string;
  original_citation_number: number | null;
  citation: string | null; // null when the cited id is no source of the search
  code: string;
  message: string;
};

// What the checks removed. The counts add up: candidate = kept + removed, and kept is the
// number of sentences in the answer.
export type ValidationReport = {
  candidate_sentence_count: number;
  kept_sentence_count: number;
  removed_sentence_count: number;
  removed_citation_count: number;
  removed_sentences: RemovedSentence[];
  removed_citations: RemovedCitation[];
};

// "two_check_v1": finished by both citation checks, with a report. "legacy": stored before the
// second check existed, with no report.
export type ValidationVersion = "two_check_v1" | "legacy";

// "1 sentence", "3 sentences", "0 citations": the noun agrees with its count.
function count(n: number, noun: string) {
  return n === 1 ? `1 ${noun}` : `${n} ${noun}s`;
}

// The server names each draft sentence by its place in the draft: "sent_3" is sentence 3.
function draftNumber(sentenceId: string) {
  return sentenceId.replace("sent_", "");
}

// The line under the answer, for example "Checked: 2 of 3 sentences kept, 1 removed, 1 citation
// removed". A legacy answer had one check and no report, so the line says that rather than
// invent counts.
export function CheckedLine({
  report,
  version,
}: {
  report?: ValidationReport | null;
  version?: ValidationVersion;
}) {
  if (!report || version === "legacy") {
    return (
      <p role="status" className="text-sm">
        Checked once by the earlier single check; no report was stored for this
        answer.
      </p>
    );
  }
  return (
    <p role="status" className="text-sm">
      Checked: {report.kept_sentence_count} of{" "}
      {count(report.candidate_sentence_count, "sentence")} kept,{" "}
      {report.removed_sentence_count} removed,{" "}
      {count(report.removed_citation_count, "citation")} removed
    </p>
  );
}

// What the checks removed and why, closed until the reader opens it, and nothing at all when
// there is no report or nothing was removed. A removed sentence is shown as a rejected draft
// sentence, never as part of the answer.
export function RemovedList({ report }: { report?: ValidationReport | null }) {
  if (!report || report.removed_sentence_count + report.removed_citation_count === 0) {
    return null;
  }
  return (
    <details className="rounded-lg border p-3 text-sm">
      <summary className="cursor-pointer font-semibold">
        What was removed and why
      </summary>
      <ul className="mt-2 list-disc space-y-2 pl-5">
        {report.removed_sentences.map((removed) => {
          // The parts of the sentence that the second check found its sources do not state.
          const unstated = removed.reasons.flatMap((reason) => reason.unstated);
          return (
            <li key={removed.sentence_id}>
              Draft sentence {draftNumber(removed.sentence_id)}: “
              <span>{removed.text}</span>” —{" "}
              {removed.reasons.map((reason) => reason.message).join(" ")}
              {unstated.length > 0 && (
                <span className="block">
                  The checker’s note: {unstated.join("; ")}
                </span>
              )}
            </li>
          );
        })}
        {report.removed_citations.map((removed) => (
          <li key={`${removed.sentence_id}-${removed.source_id}`}>
            Citation {removed.citation ?? removed.source_id} removed from draft
            sentence {draftNumber(removed.sentence_id)}: {removed.message}
          </li>
        ))}
      </ul>
    </details>
  );
}
