import { ReportProblemButton } from "./report-problem";
import Link from "next/link";

// The footer on every page (US-03-B-01, T-104): the "research, not legal advice" disclaimer and
// the link to the research terms.

export function SiteFooter() {
  return (
    <footer className="jx-footer">
      <div className="jx-container jx-footer-row">
        <p>
          <strong>Research, not legal advice.</strong>
          {" "}
          <span>
            Jurix explains statutes and court opinions with their sources. It is
            not a lawyer and does not create an attorney–client relationship.
          </span>
        </p>
        <nav aria-label="Footer">
          <Link href="/terms">Research terms</Link>
          <Link href="/glossary">Glossary</Link>
          <ReportProblemButton />
        </nav>
      </div>
    </footer>
  );
}
