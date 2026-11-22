import Link from "next/link";

// Page heading, cards, badges, callouts and tables of the shared component set (US-03-B-01, T-103).

type Tone = "neutral" | "brass" | "danger" | "success" | "warning" | "info";

export function PageHead({
  eyebrow,
  title,
  description,
  crumbs,
  actions,
}: {
  eyebrow?: string;
  title: string;
  description?: React.ReactNode;
  crumbs?: { href: string; label: string }[];
  actions?: React.ReactNode;
}) {
  return (
    <>
      {crumbs && (
        <nav aria-label="Breadcrumb" className="jx-breadcrumb">
          {crumbs.map((crumb) => (
            <span key={crumb.href}>
              <Link href={crumb.href}>{crumb.label}</Link> /
            </span>
          ))}
          <span aria-current="page">{title}</span>
        </nav>
      )}
      <div className="jx-page-head">
        <div>
          {eyebrow && <span className="jx-eyebrow">{eyebrow}</span>}
          <h1>{title}</h1>
          {description && <p>{description}</p>}
        </div>
        {actions && <div className="jx-actions">{actions}</div>}
      </div>
    </>
  );
}

export function Card({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return <section className={`jx-card ${className}`}>{children}</section>;
}

export function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: Tone }) {
  return <span className={`jx-badge ${tone === "neutral" ? "" : `jx-badge-${tone}`}`}>{children}</span>;
}

export function Callout({
  tone = "info",
  title,
  children,
}: {
  tone?: "info" | "warning" | "danger" | "success" | "brass";
  title: string;
  children?: React.ReactNode;
}) {
  return (
    <div className={`jx-callout ${tone === "info" ? "" : `jx-callout-${tone}`}`} role="note">
      <div>
        <strong>{title}</strong>
        {children}
      </div>
    </div>
  );
}

export function Table({ head, rows }: { head: string[]; rows: React.ReactNode[][] }) {
  return (
    <div className="jx-table-wrap" tabIndex={0} role="region" aria-label={head.join(", ")}>
      <table className="jx-table">
        <thead>
          <tr>
            {head.map((cell) => (
              <th key={cell} scope="col">
                {cell}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {row.map((cell, cellIndex) => (
                <td key={cellIndex}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const RESEARCH_STEPS = ["Describe", "Review facts", "Results", "Answer"];

export function ResearchSteps({ current }: { current: number }) {
  return (
    <ol className="jx-steps" aria-label="Research steps">
      {RESEARCH_STEPS.map((step, index) => (
        <li
          key={step}
          data-state={index < current ? "done" : index === current ? "current" : "todo"}
          aria-current={index === current ? "step" : undefined}
        >
          {step}
        </li>
      ))}
    </ol>
  );
}

export function AiWritten({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="jx-ai">
      <span className="jx-ai-tag">{label}</span>
      {children}
    </div>
  );
}

export function Stats({ items }: { items: { label: string; value: React.ReactNode }[] }) {
  return (
    <dl className="jx-grid jx-grid-3">
      {items.map((item) => (
        <div key={item.label} className="jx-card jx-stat">
          <dt>{item.label}</dt>
          <dd>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}
