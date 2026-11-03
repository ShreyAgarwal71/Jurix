import { apiRequest } from "@/lib/api";

export type Jurisdiction = "US-IN" | "US-FED";

export type UrgencyFlag = {
  kind: "deadline" | "court_date" | "eviction_notice";
  evidence: string;
  detected_by: "model" | "phrase_fallback";
};

export type Urgency = {
  flags: UrgencyFlag[];
  dismissed: boolean;
};

// The fields our banner needs from the larger intake response.
export type IntakeUrgency = {
  query_id: string;
  jurisdiction: Jurisdiction;
  urgency: Urgency;
};

export type LegalAidOrganization = {
  organization_id: string;
  name: string;
  jurisdiction: Jurisdiction;
  phone: string | null;
  website: string;
  notes: string | null;
};

export type LegalAidDirectory = {
  jurisdiction: Jurisdiction;
  organizations: LegalAidOrganization[];
  disclaimer: string;
};

export type UrgencyUpdate = {
  query_id: string;
  urgency: Urgency;
  disclaimer: string;
};

export async function getIntakeUrgency(
  token: string,
  queryId: string,
): Promise<IntakeUrgency> {
  return apiRequest(
    `/intake/${encodeURIComponent(queryId)}`,
    token,
  );
}

export async function getLegalAid(
  token: string,
  jurisdiction: Jurisdiction,
): Promise<LegalAidDirectory> {
  const query = new URLSearchParams({ jurisdiction });

  return apiRequest(`/legal-aid?${query.toString()}`, token);
}

export async function updateUrgencyDismissal(
  token: string,
  queryId: string,
  dismissed: boolean,
): Promise<UrgencyUpdate> {
  return apiRequest(
    `/intake/${encodeURIComponent(queryId)}/urgency`,
    token,
    {
      method: "PATCH",
      body: JSON.stringify({ dismissed }),
    },
  );
}