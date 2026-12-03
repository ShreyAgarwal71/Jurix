import type { ClauseRisk, RiskCategory } from "@/lib/documents";

const CATEGORIES: Record<RiskCategory, { label: string; meaning: string }> = {
  mandatory_arbitration: {
    label: "Mandatory arbitration",
    meaning: "Requires disputes to be resolved through binding arbitration.",
  },
  auto_renewal: {
    label: "Auto-renewal",
    meaning: "Renews the agreement unless someone cancels or gives notice.",
  },
  unilateral_amendment: {
    label: "Unilateral amendment",
    meaning:
      "Allows one party to change binding terms or rules without a new agreement.",
  },
  liability_waiver: {
    label: "Liability waiver",
    meaning:
      "Excludes liability for certain losses or limits the amount recoverable.",
  },
  non_compete: {
    label: "Non-compete",
    meaning: "Restricts working for or operating a competing business.",
  },
};

export function RiskLabel({ risk }: { risk: ClauseRisk | null | undefined }) {
  if (!risk) return null;

  return (
    // The border and the badge set the AI-written label apart from the clause's own text (criterion 22).
    <aside aria-label="Clause risk label" className="jx-stack-sm border-l-4 pl-4">
      <span className="jx-badge jx-badge-warning self-start">
        {CATEGORIES[risk.category].label}
      </span>
      <p className="jx-small">Risk label (AI-written)</p>
      <p className="whitespace-pre-wrap break-words">{risk.reason}</p>
    </aside>
  );
}

export function RiskLegend() {
  return (
    <details className="jx-card">
      <summary className="jx-label cursor-pointer">
        What the five risk categories mean
      </summary>
      <dl className="jx-stack">
        {Object.entries(CATEGORIES).map(([category, item]) => (
          <div key={category}>
            <dt className="jx-label">{item.label}</dt>
            <dd>{item.meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
