import { apiRequest } from "./api";
import type { Jurisdiction } from "./settings";

// The signed-in user's matters and the items saved in them (US-01-F, T-55 and T-56; US-04-F,
// T-60). The types below mirror 02_backend/app/schemas/matters.py and matter_items.py.

export type MatterStatus = "open" | "archived";
export type ItemType = "answer" | "case" | "statute" | "document";

export const JURISDICTIONS: Record<Jurisdiction, string> = {
  "US-IN": "Indiana + federal law",
  "US-FED": "Federal law only",
};
export const MATTER_NAME_CHARACTERS = 120;

export type Matter = {
  id: string;
  name: string;
  description: string | null;
  jurisdiction: Jurisdiction | null;
  status: MatterStatus;
  tags: string[];
  research_query_id: string | null;
  created_at: string;
  updated_at: string;
};

// Without a name, research_query_id is required and the server names the matter from that request.
export type MatterCreate = {
  name?: string;
  description?: string | null;
  jurisdiction?: Jurisdiction | null;
  status?: MatterStatus;
  tags?: string[];
  research_query_id?: string;
};

// Only the fields given change. Description and jurisdiction are cleared with null.
export type MatterUpdate = {
  name?: string;
  description?: string | null;
  jurisdiction?: Jurisdiction | null;
  status?: MatterStatus;
  tags?: string[];
};

export type MatterItem = {
  id: string;
  matter_id: string;
  item_type: ItemType;
  item_id: string;
  added_at: string;
  title: string;
  citation: string | null;
  href: string;
};

// Loads the user's matters, open before archived, newest first within each.
export function getMatters(token: string | null): Promise<Matter[]> {
  return apiRequest("/matters", token);
}

// Loads one of the user's matters.
export function getMatter(token: string | null, matterId: string): Promise<Matter> {
  return apiRequest(`/matters/${encodeURIComponent(matterId)}`, token);
}

// Creates a matter and returns it as stored.
export function createMatter(token: string | null, matter: MatterCreate): Promise<Matter> {
  return apiRequest("/matters", token, { method: "POST", body: JSON.stringify(matter) });
}

// Saves changes to one of the user's matters and returns it as stored.
export function updateMatter(
  token: string | null,
  matterId: string,
  changes: MatterUpdate,
): Promise<Matter> {
  return apiRequest(`/matters/${encodeURIComponent(matterId)}`, token, {
    method: "PATCH",
    body: JSON.stringify(changes),
  });
}

// Loads the items saved in a matter, newest first.
export function getMatterItems(token: string | null, matterId: string): Promise<MatterItem[]> {
  return apiRequest(`/matters/${encodeURIComponent(matterId)}/items`, token);
}

// Saves an answer, case, statute or document in a matter. Saving it again changes nothing.
export function addMatterItem(
  token: string | null,
  matterId: string,
  itemType: ItemType,
  itemId: string,
): Promise<MatterItem> {
  return apiRequest(`/matters/${encodeURIComponent(matterId)}/items`, token, {
    method: "POST",
    body: JSON.stringify({ item_type: itemType, item_id: itemId }),
  });
}

// A source page's "statute" or "case_law" in the words a matter item uses.
export function sourceItemType(sourceType: "statute" | "case_law"): ItemType {
  return sourceType === "case_law" ? "case" : "statute";
}

// Whether a source is a case or a statute, for an answer's citations, which do not say.
export async function getSourceItemType(token: string | null, sourceId: string): Promise<ItemType> {
  const source = await apiRequest(`/sources/${encodeURIComponent(sourceId)}`, token);
  return sourceItemType(source.source_type);
}

// Removes an item from a matter by its MatterItem id; the original stays where it was.
export async function removeMatterItem(
  token: string | null,
  matterId: string,
  matterItemId: string,
): Promise<void> {
  await apiRequest(
    `/matters/${encodeURIComponent(matterId)}/items/${encodeURIComponent(matterItemId)}`,
    token,
    { method: "DELETE" },
  );
}
