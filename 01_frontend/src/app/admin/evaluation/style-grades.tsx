import { Table } from "@/app/components/ui";
import type { AnswerCase, AnswerScores, StyleComparison } from "@/lib/evaluation";

// The two answer styles side by side (T-140, acceptance criterion 63): each answer case's
// Flesch-Kincaid grade in the Detailed and the Simple style, the Simple answer's length, and
// the two averages over the cases that passed in both styles. A run stored before T-140 has no
// Simple results, so nothing is shown for it.

const COLUMNS = [
  "Case",
  "Detailed grade",
  "Simple grade",
  "Simple words",
  "Simple longest sentence",
];
const NOT_MEASURED = "not measured";

export function StyleGrades({
  cases,
  answers,
}: {
  cases: AnswerCase[];
  answers: AnswerScores | null;
}) {
  const simple = answers?.simple;
  if (!simple) return null;
  const { comparison } = simple;
  const rows = cases.map((answerCase) => [
    answerCase.label,
    measured(answerCase.readability.grade),
    measured(answerCase.simple?.readability.grade),
    measured(answerCase.simple?.word_count),
    measured(answerCase.simple?.longest_sentence_words),
  ]);
  rows.push([
    `Average of the ${comparison.paired_cases} cases that passed in both styles`,
    measured(comparison.detailed_average),
    measured(comparison.simple_average),
    "",
    "",
  ]);
  return (
    <>
      <Table head={COLUMNS} rows={rows} />
      <p>{comparisonSentence(comparison)}</p>
    </>
  );
}

// A number the run measured, or "not measured" where it has none: a case that kept no
// sentence has no grade, and a case without a Simple result has no Simple numbers.
function measured(value: number | null | undefined) {
  return value ?? NOT_MEASURED;
}

// What the two averages say. simple_is_lower is null only when no case passed in both styles.
function comparisonSentence(comparison: StyleComparison) {
  if (comparison.simple_is_lower === null) return "No case passed in both styles.";
  return comparison.simple_is_lower
    ? "The Simple average is lower than the Detailed one."
    : "The Simple average is not lower than the Detailed one.";
}
