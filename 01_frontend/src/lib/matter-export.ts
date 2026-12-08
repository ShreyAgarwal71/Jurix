import { apiRequest } from "./api";
import {
  displayCitation,
  hitCitation,
  sourceCitation,
  type CitableHit,
  type CitableSource,
  type SourceCitation,
} from "./citations";
import { getDocument, type DocumentDetail } from "./documents";
import { getMatter, getMatterItems, type Matter, type MatterItem } from "./matters";
import { getNotes, type MatterNote } from "./notes";

// Everything a matter's export view shows, read with the existing routes only (US-07-F, T-112):
// the matter, its items, each saved answer from GET /answers/{id}, each saved case or statute
// from GET /sources/{id}, each document from GET /documents/{id}, and the notes. Nothing here
// starts model work.

export type AnswerCitation = { citation_number: number; source_id: string; citation: string; title: string };

export type SavedAnswer = {
  answer_id: string;
  status: "answered" | "insufficient_support";
  sentences: { sentence_id: string; text: string; citations: AnswerCitation[] }[];
  message: string | null;
  available_sources?: (CitableHit & { source_id: string })[];
};

export type SavedSource = CitableSource & {
  id: number;
  source_url: string;
  date_kind: "decision_date" | "effective_date";
  case_law: { court: string; court_name: string; docket_number: string } | null;
  corpus?: { current_through?: string | null } | null;
};

export type ExportAnswer = {
  item: MatterItem;
  answer: SavedAnswer;
  sources: { number: number; citation: SourceCitation; title: string }[];
};
export type ExportSource = { item: MatterItem; source: SavedSource; citation: SourceCitation };
export type ExportDocument = { item: MatterItem; document: DocumentDetail };

export type MatterExport = {
  matter: Matter;
  answers: ExportAnswer[];
  statutes: ExportSource[];
  cases: ExportSource[];
  documents: ExportDocument[];
  notes: MatterNote[];
  citations: SourceCitation[]; // every source in the order it first appears, for "Copy all sources"
};

// An answer's cited sources, one per citation number, in the order the answer first cites them.
export function answerSources(answer: SavedAnswer): ExportAnswer["sources"] {
  const hits = new Map((answer.available_sources ?? []).map((hit) => [hit.source_id, hit]));
  const listed = new Map<number, ExportAnswer["sources"][number]>();
  for (const sentence of answer.sentences) {
    for (const cited of sentence.citations) {
      if (listed.has(cited.citation_number)) continue;
      const hit = hits.get(cited.source_id);
      listed.set(cited.citation_number, {
        number: cited.citation_number,
        citation: hit ? hitCitation(hit) : displayCitation(cited.citation),
        title: cited.title,
      });
    }
  }
  return [...listed.values()];
}

async function loadAnswer(token: string | null, item: MatterItem): Promise<ExportAnswer> {
  const answer: SavedAnswer = await apiRequest(`/answers/${encodeURIComponent(item.item_id)}`, token);
  return { item, answer, sources: answerSources(answer) };
}

async function loadSource(token: string | null, item: MatterItem): Promise<ExportSource> {
  const source: SavedSource = await apiRequest(`/sources/${encodeURIComponent(item.item_id)}`, token);
  return { item, source, citation: sourceCitation(source) };
}

async function loadDocument(token: string | null, item: MatterItem): Promise<ExportDocument> {
  return { item, document: await getDocument(token, item.item_id) };
}

// The matter's sources in the order they first appear: the items as the API lists them, with
// each saved answer's sources in its place.
function citationsInOrder(
  items: MatterItem[],
  answers: ExportAnswer[],
  sources: ExportSource[],
): SourceCitation[] {
  const byAnswer = new Map(answers.map((answer) => [answer.item.id, answer]));
  const bySource = new Map(sources.map((source) => [source.item.id, source]));
  return items.flatMap((item) => {
    const answer = byAnswer.get(item.id);
    if (answer) return answer.sources.map((source) => source.citation);
    const source = bySource.get(item.id);
    return source ? [source.citation] : [];
  });
}

export async function loadMatterExport(token: string | null, matterId: string): Promise<MatterExport> {
  const [matter, items, notes] = await Promise.all([
    getMatter(token, matterId),
    getMatterItems(token, matterId),
    getNotes(token, matterId),
  ]);
  const of = (type: MatterItem["item_type"]) => items.filter((item) => item.item_type === type);
  const [answers, statutes, cases, documents] = await Promise.all([
    Promise.all(of("answer").map((item) => loadAnswer(token, item))),
    Promise.all(of("statute").map((item) => loadSource(token, item))),
    Promise.all(of("case").map((item) => loadSource(token, item))),
    Promise.all(of("document").map((item) => loadDocument(token, item))),
  ]);
  return {
    matter,
    answers,
    statutes,
    cases,
    documents,
    notes,
    citations: citationsInOrder(items, answers, [...statutes, ...cases]),
  };
}

// Whether "Copy all sources" on the matter page has anything to read: a saved answer, case or
// statute.
export async function matterHasSources(token: string | null, matterId: string): Promise<boolean> {
  const items = await getMatterItems(token, matterId);
  return items.some((item) => item.item_type !== "document");
}

// Only what "Copy all sources" on the matter page needs: the items, then each saved answer and
// saved source. Documents and notes aren't read.
export async function loadMatterCitations(token: string | null, matterId: string): Promise<SourceCitation[]> {
  const items = await getMatterItems(token, matterId);
  const sourceItems = items.filter((item) => item.item_type === "case" || item.item_type === "statute");
  const [answers, sources] = await Promise.all([
    Promise.all(items.filter((item) => item.item_type === "answer").map((item) => loadAnswer(token, item))),
    Promise.all(sourceItems.map((item) => loadSource(token, item))),
  ]);
  return citationsInOrder(items, answers, sources);
}
