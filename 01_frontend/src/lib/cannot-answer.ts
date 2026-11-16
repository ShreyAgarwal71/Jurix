export type CannotAnswer = {
  code: "no_relevant_sources" | "no_supported_answer";
  reason: string;
  message: string;
  actions: ("broaden_scope" | "edit_details")[];
  suggested_jurisdiction: "US-IN" | null;
};

export type AvailableSource = {
  source_id: string;
  title: string;
  citation: string;
  excerpt?: string; // the stored passage; an answered answer returns it for each cited source
};

// Keep the panel useful while older servers still return the legacy fields.
export function noSources(jurisdiction: string): CannotAnswer {
  const federal = jurisdiction === "US-FED";

  return {
    code: "no_relevant_sources",
    reason: "No source in the selected scope passed the relevance gate.",
    message: federal
      ? "Jurix cannot answer this from federal law alone"
      : "Jurix found no relevant law for this description",
    actions: federal
      ? ["broaden_scope", "edit_details"]
      : ["edit_details"],
    suggested_jurisdiction: federal ? "US-IN" : null,
  };
}

export function noSupport(): CannotAnswer {
  return {
    code: "no_supported_answer",
    reason: "Sources were found, but no sentence passed the answer checks.",
    message: "The retrieved sources did not support an answer that could be validated.",
    actions: ["edit_details"],
    suggested_jurisdiction: null,
  };
}