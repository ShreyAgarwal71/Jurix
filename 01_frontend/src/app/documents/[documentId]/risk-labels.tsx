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
    <aside aria-label="Clause risk label" className="space-y-2 border-l-4 pl-4">
      <span className="inline-block rounded-full border px-3 py-1 text-sm font-semibold">
        {CATEGORIES[risk.category].label}
      </span>
      <p className="text-sm font-semibold">Risk label (AI-written)</p>
      <p className="whitespace-pre-wrap break-words">{risk.reason}</p>
    </aside>
  );
}

export function RiskLegend() {
  return (
    <details className="rounded-lg border p-4">
      <summary className="min-h-11 cursor-pointer font-semibold">
        What the five risk categories mean
      </summary>
      <dl className="mt-3 space-y-3">
        {Object.entries(CATEGORIES).map(([category, item]) => (
          <div key={category}>
            <dt className="font-semibold">{item.label}</dt>
            <dd>{item.meaning}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
