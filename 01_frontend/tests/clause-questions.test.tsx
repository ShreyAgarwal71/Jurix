import { act } from "react";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ClauseList, NOT_STARTED } from "../src/app/documents/[documentId]/explanations";
import { ApiError } from "../src/lib/api";
import type { ClauseQuestion } from "../src/lib/clause-questions";
import type { DocumentDetail } from "../src/lib/documents";

// "Ask about this clause" on the document page (US-07-E, T-128). Several lines are
// role="status", so the tests find text, not the role; jsdom does not hide a closed <details>.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "token"),
  getSettings: vi.fn(),
  listClauseQuestions: vi.fn(),
  askClauseQuestion: vi.fn(),
}));
vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ isLoaded: true, isSignedIn: true, getToken: mocks.getToken }) }));
vi.mock("next/link", () => ({ default: ({ children, ...props }: React.ComponentProps<"a">) => <a {...props}>{children}</a> }));
vi.mock("../src/lib/settings", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/lib/settings")>()),
  getSettings: mocks.getSettings,
}));
vi.mock("../src/lib/clause-questions", () => ({
  listClauseQuestions: mocks.listClauseQuestions, askClauseQuestion: mocks.askClauseQuestion,
}));

const rent = "1. Rent\nThe tenant pays $900 on the first day of each month and a $50 late fee after the fifth.";
const deposit = "2. Deposit\nThe landlord holds a $900 security deposit.";
const clause = (position: number, text: string, start_char: number) => ({
  clause_id: `c${position}`, position, heading: null, text, start_char, end_char: start_char + text.length,
  heading_path: [], section_position: null, is_continuation: false, explanation: null,
});
const detail: DocumentDetail = {
  document_id: "doc-1", title: "Lease", kind: "paste", format: "text", file_name: null,
  size_bytes: null, character_count: rent.length + deposit.length, status: "ready", clause_count: 2,
  created_at: "2026-11-16T12:00:00Z", updated_at: "2026-11-16T12:00:00Z", disclaimer: "Research, not legal advice.",
  text: rent + deposit, clauses: [clause(1, rent, 0), clause(2, deposit, rent.length)],
};

const LATE_FEE = "Can the landlord charge a late fee after the fifth?";
const citation = (citation_number: number, source_id: string, cite: string) => ({
  citation_number, source_id, validated: true, support_check: "passed" as const,
  independent_check: "passed" as const, citation: cite, title: `Title of ${cite}`,
});
// A report with one removed draft sentence, so that the removed list has something to show.
const report = {
  candidate_sentence_count: 3, kept_sentence_count: 2, removed_sentence_count: 1, removed_citation_count: 0,
  removed_sentences: [{ sentence_id: "sent_2", text: "A removed draft sentence.", reasons: [
    { code: "unsupported", source_id: null, message: "Its source does not state it.", unstated: [] },
  ] }],
  removed_citations: [],
};
const answered: ClauseQuestion = {
  question_id: "cq_1", document_id: "doc-1", clause_id: "c1", question: LATE_FEE, jurisdiction: "US-IN",
  status: "answered",
  sentences: [
    { sentence_id: "sent_1", text: "A lease may set a late fee for rent paid after its due date.",
      citations: [citation(1, "1637", "Ind. Code § 32-31-3-12")] },
    { sentence_id: "sent_3", text: "The fee must be stated in the rental agreement.",
      citations: [citation(2, "1640", "Ind. Code § 32-31-3-14"), citation(1, "1637", "Ind. Code § 32-31-3-12")] },
  ],
  word_count: 24, validation_version: "two_check_v1", validation_report: report, advice_check: "not_flagged",
  cannot_answer: null, available_sources: [], created_at: "2026-11-16T15:05:00Z",
  case_treatment_notice: "Jurix does not verify whether a cited case has been overruled or superseded.",
};
const noAnswer: ClauseQuestion = {
  ...answered, question_id: "cq_2", jurisdiction: "US-FED", status: "no_answer", sentences: [], word_count: 0,
  advice_check: null, validation_report: report,
  cannot_answer: {
    code: "no_supported_answer", reason: "Sources were found, but no sentence passed the answer checks.",
    message: "Jurix cannot answer this from federal law alone", actions: ["broaden_scope", "edit_details"],
    suggested_jurisdiction: "US-IN",
  },
};
const CHECKED = "Checked: 2 of 3 sentences kept, 1 removed, 0 citations removed";
const WAITING = "Jurix is searching the law and checking every sentence. This can take a minute when the shared AI service is busy.";

// A promise the test settles itself, to hold a request under way.
function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((r) => { resolve = r; });
  return { promise, resolve };
}
const settle = () => act(async () => {});
const renderList = () => render(<ClauseList document={detail} progress={NOT_STARTED} onChanged={vi.fn()} />);
// The clause with this number, to look inside it alone.
const card = (position: number) =>
  within(screen.getByRole("button", { name: `Clause ${position}` }).closest("article") as HTMLElement);
const jurisdictionOf = (position: number) => card(position).getByLabelText("Jurisdiction") as HTMLSelectElement;
const questionOf = (position: number) => card(position).getByLabelText("Your question") as HTMLTextAreaElement;
const askIn = (position: number, question: string) => {
  fireEvent.change(questionOf(position), { target: { value: question } });
  fireEvent.click(card(position).getByRole("button", { name: "Ask" }));
};

afterEach(cleanup);
beforeEach(() => {
  vi.resetAllMocks();
  mocks.getToken.mockResolvedValue("token");
  mocks.getSettings.mockResolvedValue({ default_jurisdiction: "US-IN" });
  mocks.listClauseQuestions.mockResolvedValue([]);
});

it("1. puts the form under each clause with the Settings default, and keeps a pick made before it arrives", async () => {
  renderList();
  await settle();
  expect(card(1).getByText("Ask about this clause").closest("summary")).toBeTruthy();
  expect(questionOf(1)).toBeTruthy();
  expect(jurisdictionOf(1).value).toBe("US-IN");
  expect(jurisdictionOf(2).value).toBe("US-IN");
  cleanup();

  const late = deferred<{ default_jurisdiction: string }>();
  mocks.getSettings.mockReturnValue(late.promise);
  renderList();
  await settle();
  expect(jurisdictionOf(1).value).toBe("");
  fireEvent.change(jurisdictionOf(1), { target: { value: "US-FED" } });
  await act(async () => { late.resolve({ default_jurisdiction: "US-IN" }); });
  expect(jurisdictionOf(1).value).toBe("US-FED");
  expect(jurisdictionOf(2).value).toBe("US-IN");
});

it("2. refuses a question under 5 or over 500 code points, and one without a jurisdiction, sending nothing", async () => {
  mocks.getSettings.mockResolvedValue({ default_jurisdiction: null });
  renderList();
  await settle();

  askIn(1, "  Rent  ");
  const alert = card(1).getByRole("alert");
  expect(alert.textContent).toBe("Write a question of 5 to 500 characters. Yours has 4.");
  expect(questionOf(1).getAttribute("aria-invalid")).toBe("true");
  expect(questionOf(1).getAttribute("aria-describedby")).toBe(alert.id);

  // 501 code points are 1,002 UTF-16 units: the count is the server's, not .length.
  askIn(1, "🏠".repeat(501));
  expect(card(1).getByRole("alert").textContent).toBe("Write a question of 5 to 500 characters. Yours has 501.");

  askIn(1, LATE_FEE);
  expect(card(1).getByRole("alert").textContent).toBe("Choose a jurisdiction first.");
  await settle();
  expect(mocks.askClauseQuestion).not.toHaveBeenCalled();
});

it("3. sends one request for two quick submits, shows the waiting line, then the answer under the clause", async () => {
  const reply = deferred<ClauseQuestion>();
  mocks.askClauseQuestion.mockReturnValue(reply.promise);
  renderList();
  await settle();

  askIn(1, `  ${LATE_FEE} `);
  // A second submit that the disabled button cannot block: only the guard stops it.
  fireEvent.submit(questionOf(1).closest("form")!);
  await settle();
  expect(mocks.askClauseQuestion).toHaveBeenCalledTimes(1);
  expect(mocks.askClauseQuestion).toHaveBeenCalledWith("token", "doc-1", "c1", LATE_FEE, "US-IN");
  expect(card(1).getByText(WAITING)).toBeTruthy();
  expect((card(1).getByRole("button", { name: "Checking the law…" }) as HTMLButtonElement).disabled).toBe(true);

  await act(async () => { reply.resolve(answered); });
  expect(card(1).queryByText(WAITING)).toBeNull();
  expect(card(1).getByText("Questions about this clause (1)")).toBeTruthy();
  expect(card(1).getByText(`“${LATE_FEE}”`)).toBeTruthy();

  const quote = card(1).getByText("The clause").closest("blockquote")!;
  expect(quote.className).toContain("jx-quote");
  expect(quote.textContent).toContain(rent);
  const answer = card(1).getByText("Answer (AI-written)");
  expect(quote.compareDocumentPosition(answer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

  const href = (source: string) => `/sources/${source}?question_id=cq_1&document_id=doc-1&cited=1`;
  const markers = card(1).getAllByRole("link", { name: /^Source \d/ });
  expect(markers.map((marker) => [marker.textContent, marker.getAttribute("href")])).toEqual([
    ["[1]", href("1637")], ["[2]", href("1640")], ["[1]", href("1637")],
  ]);
  expect(card(1).getByText("24 words")).toBeTruthy();
  expect(card(1).getByText("✓ Advice check: not flagged")).toBeTruthy();
  expect(card(1).getByText(CHECKED)).toBeTruthy();
  expect(card(1).getByText("What was removed and why")).toBeTruthy();
  expect(card(1).getByText(answered.case_treatment_notice)).toBeTruthy();
  expect(card(2).queryByText(/Questions about this clause/)).toBeNull();
});

it("4. shows a no_answer reply without a partial answer, and asks the same question again in Indiana + federal law", async () => {
  mocks.askClauseQuestion.mockResolvedValueOnce(noAnswer).mockReturnValueOnce(new Promise(() => {}));
  renderList();
  await settle();

  fireEvent.change(jurisdictionOf(1), { target: { value: "US-FED" } });
  askIn(1, LATE_FEE);
  await settle();
  expect(card(1).getByText("Jurix cannot answer this from federal law alone")).toBeTruthy();
  expect(card(1).getByText(noAnswer.cannot_answer!.reason)).toBeTruthy();
  expect(card(1).getByText(/· Federal law only$/)).toBeTruthy();
  expect(card(1).getByText(CHECKED)).toBeTruthy();
  expect(card(1).queryByText("Answer (AI-written)")).toBeNull();
  expect(card(1).queryByRole("link", { name: /^Source / })).toBeNull();
  expect(card(1).queryByText("What was removed and why")).toBeNull();

  fireEvent.click(card(1).getByRole("button", { name: "Ask again in Indiana + federal law" }));
  await settle();
  expect(mocks.askClauseQuestion).toHaveBeenLastCalledWith("token", "doc-1", "c1", LATE_FEE, "US-IN");
  expect((card(1).getByRole("button", { name: "Ask again in Indiana + federal law" }) as HTMLButtonElement).disabled).toBe(true);
});

it("5. loads the stored questions once for the document and shows each under its clause, newest first, with its time", async () => {
  const older = { ...answered, question_id: "cq_0", question: "What is the rent?", created_at: "2026-11-16T09:00:00Z" };
  const other = { ...noAnswer, question_id: "cq_9", clause_id: "c2", question: "Who holds the deposit?" };
  mocks.listClauseQuestions.mockResolvedValue([answered, other, older]);
  renderList();
  await settle();

  const heading = card(1).getByText("Questions about this clause (2)");
  expect(heading.closest("details")).toBeNull();
  const asked = card(1).getAllByText(/^“.*”$/).map((line) => line.textContent);
  expect(asked).toEqual([`“${LATE_FEE}”`, "“What is the rent?”"]);
  const time = new Date(answered.created_at).toLocaleString(undefined, { dateStyle: "long", timeStyle: "short" });
  expect(card(1).getByText(`Asked ${time} · Indiana + federal law`)).toBeTruthy();
  expect(card(2).getByText("Questions about this clause (1)")).toBeTruthy();
  expect(card(2).getByText("“Who holds the deposit?”")).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Full text" }));
  fireEvent.click(screen.getByRole("button", { name: "Show clauses" }));
  await settle();
  expect(card(1).getByText("Questions about this clause (2)")).toBeTruthy();
  expect(mocks.listClauseQuestions).toHaveBeenCalledTimes(1);
  expect(mocks.listClauseQuestions).toHaveBeenCalledWith("token", "doc-1");
});

it("6. shows the server's message after a failed request, reads the list again, and puts the next answer first", async () => {
  const older = { ...answered, question_id: "cq_0", question: "What is the rent?", created_at: "2026-11-16T09:00:00Z" };
  mocks.listClauseQuestions.mockResolvedValue([older]);
  mocks.askClauseQuestion.mockRejectedValueOnce(new ApiError("The answer took too long. Try again.", 504));
  renderList();
  await settle();

  askIn(1, LATE_FEE);
  await settle();
  expect(card(1).getByRole("alert").textContent).toBe("The answer took too long. Try again.");
  expect(mocks.listClauseQuestions).toHaveBeenCalledTimes(2);

  mocks.askClauseQuestion.mockResolvedValueOnce(answered);
  const button = card(1).getByRole("button", { name: "Ask" }) as HTMLButtonElement;
  expect(button.disabled).toBe(false);
  fireEvent.click(button);
  await settle();
  expect(mocks.askClauseQuestion).toHaveBeenCalledTimes(2);
  expect(card(1).queryByRole("alert")).toBeNull();
  expect(card(1).getByText("Questions about this clause (2)")).toBeTruthy();
  const asked = card(1).getAllByText(/^“.*”$/).map((line) => line.textContent);
  expect(asked).toEqual([`“${LATE_FEE}”`, "“What is the rent?”"]);
});

it("7. shows a retry line when the stored questions fail to load, with the clauses and their forms still there", async () => {
  mocks.listClauseQuestions.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce([answered]);
  renderList();
  await settle();

  expect(card(1).getByText("Your earlier questions could not be loaded.")).toBeTruthy();
  expect(card(2).getByText("Your earlier questions could not be loaded.")).toBeTruthy();
  expect(questionOf(1)).toBeTruthy();
  expect(questionOf(2)).toBeTruthy();

  fireEvent.click(card(1).getByRole("button", { name: "Try again" }));
  await settle();
  expect(mocks.listClauseQuestions).toHaveBeenCalledTimes(2);
  expect(screen.queryByText("Your earlier questions could not be loaded.")).toBeNull();
  expect(card(1).getByText("Questions about this clause (1)")).toBeTruthy();
});

it("8. keeps a request under way when the cards leave the screen, and shows its answer after", async () => {
  const reply = deferred<ClauseQuestion>();
  mocks.askClauseQuestion.mockReturnValue(reply.promise);
  const { container } = renderList();
  await settle();

  askIn(1, LATE_FEE);
  await settle();
  fireEvent.click(screen.getByRole("button", { name: "Full text" }));
  expect(container.querySelectorAll("article")).toHaveLength(0);
  fireEvent.click(screen.getByRole("button", { name: "Show clauses" }));

  const button = card(1).getByRole("button", { name: "Checking the law…" }) as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(card(1).getByText(WAITING)).toBeTruthy();

  await act(async () => { reply.resolve(answered); });
  expect(card(1).getByText("Questions about this clause (1)")).toBeTruthy();
  expect((card(1).getByRole("button", { name: "Ask" }) as HTMLButtonElement).disabled).toBe(false);
  expect(mocks.askClauseQuestion).toHaveBeenCalledTimes(1);
});

// Pins the quote's cut: whole at 1,500 code points, the first 1,500 and "…" at 1,501. The
// emoji make a count in UTF-16 units cut both.
it("9. quotes a clause of 1,500 code points whole and cuts one of 1,501 after 1,500 with …", async () => {
  const exact = "🏠".repeat(1500);
  const document = { ...detail, clauses: [clause(1, exact, 0), clause(2, exact + "X", 1500)] };
  mocks.listClauseQuestions.mockResolvedValue([
    answered, { ...answered, question_id: "cq_9", clause_id: "c2" },
  ]);
  render(<ClauseList document={document} progress={NOT_STARTED} onChanged={vi.fn()} />);
  await settle();

  const quoted = (position: number) =>
    card(position).getByText("The clause").closest("blockquote")!.querySelector("p:last-child")!.textContent;
  expect(quoted(1)).toBe(exact);
  expect(quoted(2)).toBe(exact + "…");
});

// Pins withQuestion's question_id check: an answer that a re-read list already holds is not
// listed twice.
it("10. lists a finished question once when a list read during its request already holds it", async () => {
  const reply = deferred<ClauseQuestion>();
  mocks.askClauseQuestion.mockImplementation(async (_token: string, _document: string, clauseId: string) => {
    if (clauseId === "c1") return reply.promise;
    throw new ApiError("The answer took too long. Try again.", 504);
  });
  mocks.listClauseQuestions.mockResolvedValueOnce([]).mockResolvedValueOnce([answered]);
  renderList();
  await settle();

  askIn(1, LATE_FEE);
  askIn(2, "Who holds the deposit?");
  await settle();
  expect(mocks.listClauseQuestions).toHaveBeenCalledTimes(2);
  expect(card(1).getByText("Questions about this clause (1)")).toBeTruthy();

  await act(async () => { reply.resolve(answered); });
  expect(card(1).getByText("Questions about this clause (1)")).toBeTruthy();
  expect(card(1).getAllByText(`“${LATE_FEE}”`)).toHaveLength(1);
});

// Pins mergeLoaded: a question answered on this page stays, first, when a later list read
// comes back without it.
it("11. keeps a question answered on this page when a later list read lacks it", async () => {
  const older = { ...answered, question_id: "cq_0", question: "What is the rent?", created_at: "2026-11-16T09:00:00Z" };
  mocks.listClauseQuestions.mockResolvedValue([older]);
  mocks.askClauseQuestion.mockImplementation(async (_token: string, _document: string, clauseId: string) => {
    if (clauseId === "c1") return answered;
    throw new ApiError("The answer took too long. Try again.", 504);
  });
  renderList();
  await settle();

  askIn(1, LATE_FEE);
  await settle();
  askIn(2, "Who holds the deposit?");
  await settle();
  expect(mocks.listClauseQuestions).toHaveBeenCalledTimes(2);
  expect(card(1).getByText("Questions about this clause (2)")).toBeTruthy();
  const asked = card(1).getAllByText(/^“.*”$/).map((line) => line.textContent);
  expect(asked).toEqual([`“${LATE_FEE}”`, "“What is the rent?”"]);
});

// Pins the "Ask again" condition: a "cannot answer" result offers it only when the server
// lists broaden_scope and suggests a scope.
it("12. offers no Ask again when the server lists no broaden_scope or suggests no scope", async () => {
  const indiana: ClauseQuestion = {
    ...noAnswer, question_id: "cq_3", jurisdiction: "US-IN",
    cannot_answer: {
      ...noAnswer.cannot_answer!, message: "Jurix cannot answer this from Indiana and federal law",
      actions: [], suggested_jurisdiction: null,
    },
  };
  const noSuggestion: ClauseQuestion = {
    ...noAnswer, question_id: "cq_4", clause_id: "c2",
    cannot_answer: { ...noAnswer.cannot_answer!, actions: ["broaden_scope"], suggested_jurisdiction: null },
  };
  mocks.listClauseQuestions.mockResolvedValue([indiana, noSuggestion]);
  renderList();
  await settle();

  expect(card(1).getByText("Jurix cannot answer this from Indiana and federal law")).toBeTruthy();
  expect(card(1).getByText(noAnswer.cannot_answer!.reason)).toBeTruthy();
  expect(card(2).getByText("Jurix cannot answer this from federal law alone")).toBeTruthy();
  expect(card(2).getByText(noAnswer.cannot_answer!.reason)).toBeTruthy();
  expect(screen.queryByRole("button", { name: /^Ask again/ })).toBeNull();
});

it("13. shows a failed request's message with its Reference line", async () => {
  mocks.listClauseQuestions.mockResolvedValue([]);
  mocks.askClauseQuestion.mockRejectedValueOnce(new ApiError(
    "The answer took too long. Try again.", 504, "answer_timeout", [], { requestId: "req-ask" },
  ));
  renderList();
  await settle();
  askIn(1, LATE_FEE);
  await settle();
  expect(card(1).getByRole("alert").textContent).toBe("The answer took too long. Try again.");
  expect(card(1).getByText("Reference: answer_timeout, request req-ask")).toBeTruthy();
});
