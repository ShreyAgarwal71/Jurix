import "@testing-library/jest-dom/vitest";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import SettingsPage from "../src/app/settings/page";
import AnswerPage from "../src/app/research/answer/page";
import SavedAnswerPage from "../src/app/research/history/answer/[answerId]/page";
import { AnswerStyleLine } from "../src/app/components/answer-style-line";

// Tests for the answer style (T-141, T-142 part 2): the "Answer style" setting on /settings and
// the line under an answer's "Checked" line on the answer page and the saved-answer page. Clerk,
// next/navigation, next/link, the settings requests and apiRequest are mocked, so no server or
// account is needed.

const mocks = vi.hoisted(() => ({
  getToken: vi.fn(async () => "test-token"),
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
  apiRequest: vi.fn(),
}));

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({
    isLoaded: true,
    isSignedIn: true,
    getToken: mocks.getToken,
  }),
}));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn() }),
  useSearchParams: () => new URLSearchParams("retrieval_id=ret_demo_01"),
  useParams: () => ({ answerId: "ans_test_01" }),
}));
vi.mock("next/link", () => ({
  default: ({ children, ...props }: React.ComponentProps<"a">) => (
    <a {...props}>{children}</a>
  ),
}));
vi.mock("../src/lib/settings", async (original) => ({
  ...(await original<typeof import("../src/lib/settings")>()),
  getSettings: mocks.getSettings,
  updateSettings: mocks.updateSettings,
}));
vi.mock("../src/lib/api", async (original) => ({
  ...(await original<typeof import("../src/lib/api")>()),
  apiRequest: mocks.apiRequest,
}));
// Keep the nonurgent saved-request lookup separate from the generation-response mock.
vi.mock("../src/lib/urgency", async (original) => ({
  ...(await original<typeof import("../src/lib/urgency")>()),
  getIntakeUrgency: async (_token: string, queryId: string) => ({
    query_id: queryId,
    jurisdiction: "US-IN",
    urgency: { flags: [], dismissed: false },
  }),
}));
vi.mock("../src/app/settings/my-reports", () => ({
  MyProblemReports: () => null,
}));

// GET /users/me for an account that chose Simple.
const STORED = {
  email: "rachel@example.com",
  display_name: "Rachel",
  default_jurisdiction: "US-IN",
  theme: "system",
  walkthrough_seen: false,
  answer_style: "simple",
};

// A Simple answer whose checks removed one draft sentence, so the removed list renders. The
// counts come from the API's fields, not from the sentences' text.
const SIMPLE = {
  answer_id: "ans_test_01",
  query_id: "qry_demo_01",
  retrieval_id: "ret_demo_01",
  facts_revision: 1,
  status: "answered",
  sentences: [
    {
      sentence_id: "sent_1",
      text: "A landlord must return the deposit within 45 days after the lease ends.",
      citations: [
        {
          citation_number: 1,
          source_id: "1637",
          validated: true,
          citation: "Ind. Code § 32-31-3-12",
          title: "Return of deposits; deductions; liability",
        },
      ],
    },
    {
      sentence_id: "sent_2",
      text: "The landlord must send a list of damages in that time.",
      citations: [
        {
          citation_number: 2,
          source_id: "1640",
          validated: true,
          citation: "Ind. Code § 32-31-3-14",
          title: "Notice of damages; refund of remaining deposits",
        },
      ],
    },
  ],
  word_count: 46,
  answer_style: "simple",
  longest_sentence_words: 22,
  message: null,
  disclaimer: "Research, not legal advice.",
  case_treatment_notice:
    "Jurix does not verify whether a cited case has been overruled or superseded.",
  validation_version: "two_check_v1",
  validation_report: {
    candidate_sentence_count: 3,
    kept_sentence_count: 2,
    removed_sentence_count: 1,
    removed_citation_count: 0,
    removed_sentences: [
      {
        sentence_id: "sent_3",
        text: "The tenant always gets the whole deposit back.",
        reasons: [
          {
            code: "support_check_failed",
            source_id: null,
            message: "The cited sources do not support the sentence.",
            unstated: [],
          },
        ],
      },
    ],
    removed_citations: [],
  },
};
const CHECKED_LINE =
  "Checked: 2 of 3 sentences kept, 1 removed, 0 citations removed";
const NO_SUPPORT =
  "The retrieved sources did not support an answer that could be validated.";
// A "cannot answer" result in Simple as the API sends it; its tests add a stray word count.
const CANNOT_ANSWER = {
  ...SIMPLE,
  status: "insufficient_support",
  sentences: [],
  word_count: 0,
  longest_sentence_words: 0,
  message: NO_SUPPORT,
};

// Every request of the answer pages returns the given answer.
function answerIs(answer: object) {
  mocks.apiRequest.mockResolvedValue(answer);
}

function styleSelect() {
  return screen.getByLabelText("Answer style") as HTMLSelectElement;
}

function save() {
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
}

afterEach(() => {
  cleanup();
});
beforeEach(() => {
  vi.clearAllMocks();
  mocks.getSettings.mockResolvedValue(STORED);
  mocks.updateSettings.mockImplementation(
    async (_token: string, changes: object) => ({
      ...STORED,
      ...changes,
    }),
  );
  answerIs(SIMPLE);
});

describe("settings page: the answer style", () => {
  it("shows the stored Simple style", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");
    expect(styleSelect().value).toBe("simple");
  });

  it("offers exactly Detailed and Simple", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");
    const options = Array.from(styleSelect().querySelectorAll("option")).map(
      (option) => [option.value, option.textContent],
    );
    expect(options).toEqual([
      ["detailed", "Detailed"],
      ["simple", "Simple"],
    ]);
  });

  it("shows Detailed when the API sends no style", async () => {
    mocks.getSettings.mockResolvedValue({ ...STORED, answer_style: undefined });
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");
    expect(styleSelect().value).toBe("detailed");
  });

  it("sends a chosen Simple on Save, shows Saved and keeps Simple selected", async () => {
    mocks.getSettings.mockResolvedValue({
      ...STORED,
      answer_style: "detailed",
    });
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");

    fireEvent.change(styleSelect(), { target: { value: "simple" } });
    save();

    expect((await screen.findByRole("status")).textContent).toBe("Saved");
    expect(mocks.updateSettings).toHaveBeenCalledWith("test-token", {
      default_jurisdiction: "US-IN",
      theme: "system",
      answer_style: "simple",
      display_name: "Rachel",
    });
    expect(styleSelect().value).toBe("simple");
  });

  it("sends no answer_style when only the theme changed", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");

    fireEvent.change(screen.getByLabelText("Display theme"), {
      target: { value: "dark" },
    });
    save();

    await screen.findByText("Saved");
    const sent = mocks.updateSettings.mock.calls[0][1];
    expect(sent.theme).toBe("dark");
    expect(sent).not.toHaveProperty("answer_style");
  });

  it("hides Saved when the style changes after a save", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");
    save();
    await screen.findByText("Saved");

    fireEvent.change(styleSelect(), { target: { value: "detailed" } });

    expect(screen.queryByText("Saved")).toBeNull();
  });

  it("gives the select the hint as its description", async () => {
    render(<SettingsPage />);
    await screen.findByLabelText("Answer style");
    expect(styleSelect()).toHaveAccessibleDescription(
      "Simple answers use shorter sentences and plainer words. The style applies only to " +
        "research answers written after you save; answers you already have keep their style.",
    );
  });
});

describe("answer page: the style line", () => {
  it("shows the Simple line right after the Checked line and before the removed list", async () => {
    render(<AnswerPage />);
    const checked = await screen.findByText(CHECKED_LINE);
    const line = screen.getByText(
      "Style: Simple · 46 words · longest sentence: 22 words",
    );

    expect(checked.nextElementSibling).toBe(line);
    expect(line.nextElementSibling?.tagName).toBe("DETAILS");
    within(line.nextElementSibling as HTMLElement).getByText(
      "What was removed and why",
    );
  });

  it("shows the Detailed line with the API's counts", async () => {
    answerIs({
      ...SIMPLE,
      answer_style: "detailed",
      word_count: 62,
      longest_sentence_words: 32,
    });
    render(<AnswerPage />);
    await screen.findByText(
      "Style: Detailed · 62 words · longest sentence: 32 words",
    );
  });

  it("follows every sentence of a Simple answer with its marker and shows the Checked line", async () => {
    render(<AnswerPage />);
    await screen.findByText(CHECKED_LINE);
    // Criterion 62: a Simple answer is still cited sentence by sentence and still checked.
    const paragraph = screen.getByText(SIMPLE.sentences[0].text).closest("p")!;
    expect(paragraph.children).toHaveLength(SIMPLE.sentences.length);
    SIMPLE.sentences.forEach((sentence, index) => {
      const span = paragraph.children[index];
      const marker = span.querySelector(".jx-marker");
      const citation = sentence.citations[0];
      expect(marker).toHaveAccessibleName(
        `Source ${citation.citation_number}: ${citation.citation}`,
      );
      expect(span.textContent).toBe(
        `${sentence.text}[${citation.citation_number}] `,
      );
    });
  });

  it("names only the style for a cannot-answer result", async () => {
    answerIs({ ...CANNOT_ANSWER, word_count: 99 });
    render(<AnswerPage />);
    await screen.findByText(NO_SUPPORT);
    screen.getByText("Style: Simple");
    expect(screen.queryByText(/\d+ words/)).toBeNull();
  });

  it("shows the word count alone for an answer without a style", async () => {
    answerIs({
      ...SIMPLE,
      word_count: 62,
      answer_style: undefined,
      longest_sentence_words: undefined,
    });
    render(<AnswerPage />);
    await screen.findByText(CHECKED_LINE);
    screen.getByText("62 words");
    expect(screen.queryByText(/Style:/)).toBeNull();
  });
});

describe("saved-answer page: the style line", () => {
  it("shows the same line right under its Checked line", async () => {
    render(<SavedAnswerPage />);
    const checked = await screen.findByText(CHECKED_LINE);
    const line = screen.getByText(
      "Style: Simple · 46 words · longest sentence: 22 words",
    );
    expect(checked.nextElementSibling).toBe(line);
    expect(line.nextElementSibling?.tagName).toBe("DETAILS");
  });

  it("names only the style for a saved cannot-answer result with a word count", async () => {
    answerIs({ ...CANNOT_ANSWER, word_count: 99 });
    render(<SavedAnswerPage />);
    const checked = await screen.findByText(CHECKED_LINE);
    expect(checked.nextElementSibling?.textContent).toBe("Style: Simple");
    expect(screen.queryByText(/\d+ words/)).toBeNull();
  });
});

describe("the style line component", () => {
  it("renders nothing without a style and without words", () => {
    const { container } = render(
      <AnswerStyleLine wordCount={0} longestSentenceWords={0} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("gives no counts when the answer has no words, even with a longest sentence", () => {
    const { container } = render(
      <AnswerStyleLine
        style="simple"
        wordCount={null}
        longestSentenceWords={22}
      />,
    );
    const paragraphs = container.querySelectorAll("p");
    expect(paragraphs).toHaveLength(1);
    expect(paragraphs[0].textContent).toBe("Style: Simple");
  });
});
