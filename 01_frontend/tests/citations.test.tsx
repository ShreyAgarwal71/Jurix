import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CopyAllSources } from "../src/app/components/source-citations";
import {
  bluebookCitation,
  copyAllList,
  displayCitation,
  hitCitation,
  sourceCitation,
  type CitableSource,
} from "../src/lib/citations";

// Tests for the Bluebook citations and the "Copy all sources" list (US-07-F, T-114).

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ getToken: async () => "token" }),
}));

afterEach(cleanup);

function statute(jurisdiction: string, codeTitle: string, section: string): CitableSource {
  return {
    source_type: "statute",
    title: "A section",
    citation: "stored citation",
    jurisdiction,
    date: null,
    case_law: null,
    statute: { code_title: codeTitle, section },
  };
}

function opinion(citation: string, court: string | null, date: string | null): CitableSource {
  return {
    source_type: "case_law",
    title: "Doe v. Roe",
    citation,
    jurisdiction: "US-IN",
    date,
    case_law: court ? { court } : null,
    statute: null,
  };
}

describe("Bluebook form", () => {
  it("cites an Indiana statute by its section", () => {
    expect(bluebookCitation(statute("US-IN", "32", "32-31-3-12"))).toBe("Ind. Code § 32-31-3-12");
  });

  it("cites a federal statute by its title and section", () => {
    expect(bluebookCitation(statute("US-FED", "15", "1681"))).toBe("15 U.S.C. § 1681");
  });

  it("cites an opinion by its name, reporter, court and year", () => {
    expect(bluebookCitation(opinion("113 N.E.3d 611", "ind", "2020-05-01"))).toBe(
      "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)",
    );
    expect(bluebookCitation(opinion("150 N.E.3d 1", "indctapp", "2021-03-05"))).toBe(
      "Doe v. Roe, 150 N.E.3d 1 (Ind. Ct. App. 2021)",
    );
  });

  it("keeps a stored slip-opinion citation as it is", () => {
    const slip = "Doe v. Roe, No. 24A-PL-2270 (Ind. Ct. App. May 30, 2025)";
    expect(bluebookCitation(opinion(slip, "indctapp", "2025-05-30"))).toBe(slip);
  });

  it("dates a statute by the year its code was last refreshed", () => {
    const refreshed = { corpus: { last_refreshed: "2026-10-11T15:45:31Z" } };
    expect(bluebookCitation({ ...statute("US-IN", "32", "32-31-3-12"), ...refreshed })).toBe(
      "Ind. Code § 32-31-3-12 (2026)",
    );
    expect(bluebookCitation({ ...statute("US-FED", "15", "1681"), ...refreshed })).toBe("15 U.S.C. § 1681 (2026)");
    expect(bluebookCitation({ ...statute("US-IN", "32", "32-31-3-12"), corpus: { last_refreshed: null } })).toBe(
      "Ind. Code § 32-31-3-12",
    );
  });

  it("invents nothing when the court or the year is missing", () => {
    expect(bluebookCitation(opinion("113 N.E.3d 611", null, "2020-05-01"))).toBeNull();
    expect(bluebookCitation(opinion("113 N.E.3d 611", "ca7", "2020-05-01"))).toBeNull();
    expect(bluebookCitation(opinion("113 N.E.3d 611", "ind", null))).toBeNull();
    expect(bluebookCitation(statute("US-FED", "", "1681"))).toBeNull();
  });

  it("knows a court by its name as a search hit gives it", () => {
    expect(
      hitCitation({
        source_type: "case",
        title: "Doe v. Roe",
        citation: "150 N.E.3d 1",
        jurisdiction: "US-IN",
        court: "Indiana Court of Appeals",
        decision_date: "2021-03-05",
        code_title: null,
        section: null,
      }).bluebook,
    ).toBe("Doe v. Roe, 150 N.E.3d 1 (Ind. Ct. App. 2021)");
  });

  it("formats a search hit the same way as its source", () => {
    expect(
      hitCitation({
        source_type: "case",
        title: "Doe v. Roe",
        citation: "113 N.E.3d 611",
        jurisdiction: "US-IN",
        court: "ind",
        decision_date: "2020-05-01",
        code_title: null,
        section: null,
      }),
    ).toEqual({ kind: "case", bluebook: "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)", display: "113 N.E.3d 611" });
  });

  it("dates a statute search hit with the same year as its source", () => {
    const hit = hitCitation({
      source_type: "statute",
      title: "A section",
      citation: "stored citation",
      jurisdiction: "US-IN",
      court: null,
      decision_date: null,
      code_title: "32",
      section: "32-31-3-12",
      corpus_refreshed_at: "2026-10-11T15:45:31Z",
    });
    const source = sourceCitation({
      ...statute("US-IN", "32", "32-31-3-12"),
      corpus: { last_refreshed: "2026-10-11T15:45:31Z" },
    });
    expect(hit).toEqual(source);
    expect(hit.bluebook).toBe("Ind. Code § 32-31-3-12 (2026)");
  });
});

describe("Copy all sources", () => {
  const indiana = sourceCitation(statute("US-IN", "32", "32-31-3-12"));
  const federal = sourceCitation(statute("US-FED", "15", "1681"));
  const deposit = sourceCitation(opinion("113 N.E.3d 611", "ind", "2020-05-01"));

  it("lists statutes first, then cases, each once, in the order they first appear", () => {
    expect(copyAllList([deposit, federal, deposit, indiana, federal])).toBe(
      ["15 U.S.C. § 1681", "Ind. Code § 32-31-3-12", "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)"].join("\n"),
    );
  });

  it("lists a statute once when two copies differ only in the refresh year, keeping the first", () => {
    const old = displayCitation("Ind. Code § 32-31-3-12 (2026)");
    const newer = displayCitation("Ind. Code § 32-31-3-12 (2027)");
    expect(copyAllList([old, newer])).toBe("Ind. Code § 32-31-3-12 (2026)");
    expect(copyAllList([indiana, newer])).toBe("Ind. Code § 32-31-3-12");
  });

  it("keeps two different sections and two cases that differ in their year", () => {
    const rent = displayCitation("Ind. Code § 32-31-3-12 (2026)");
    const other = displayCitation("Ind. Code § 32-31-3-13 (2026)");
    const early = displayCitation("Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)");
    const later = displayCitation("Doe v. Roe, 113 N.E.3d 611 (Ind. 2021)");
    expect(copyAllList([early, rent, later, other, rent])).toBe(
      [
        "Ind. Code § 32-31-3-12 (2026)",
        "Ind. Code § 32-31-3-13 (2026)",
        "Doe v. Roe, 113 N.E.3d 611 (Ind. 2020)",
        "Doe v. Roe, 113 N.E.3d 611 (Ind. 2021)",
      ].join("\n"),
    );
  });

  it("copies the stored citation of a source it couldn't format", () => {
    expect(copyAllList([sourceCitation(opinion("113 N.E.3d 611", null, null)), displayCitation("4 U.S.C. § 113")])).toBe(
      "4 U.S.C. § 113\n113 N.E.3d 611",
    );
  });

  it("says No sources to copy for an empty list", () => {
    expect(copyAllList([])).toBe("");
    render(<CopyAllSources citations={[]} />);
    const button = screen.getByRole("button", { name: "No sources to copy" });
    expect(button.hasAttribute("disabled")).toBe(true);
  });

  it("copies the list as plain text", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<CopyAllSources citations={[deposit, indiana]} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy all sources" }));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeTruthy();
    expect(writeText).toHaveBeenCalledWith("Ind. Code § 32-31-3-12\nDoe v. Roe, 113 N.E.3d 611 (Ind. 2020)");
  });

  it("shows the list to copy by hand when the clipboard is blocked", async () => {
    Object.assign(navigator, { clipboard: { writeText: vi.fn().mockRejectedValue(new Error("blocked")) } });
    render(<CopyAllSources citations={[indiana]} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy all sources" }));
    const field = (await screen.findByLabelText(/Select the text and copy it yourself/)) as HTMLTextAreaElement;
    expect(field.value).toBe("Ind. Code § 32-31-3-12");
  });
});
