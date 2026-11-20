import { apiRequest } from "./api";

export const DELETED_MESSAGE = "Your account and its data were deleted";
export const DELETION_FAILED = "Deletion did not complete, nothing was removed. Try again.";
export const DELETION_PENDING = "Account deletion is still being completed. Check again shortly.";
export const DELETION_UNCONFIRMED = "The deletion result could not be confirmed. Check again before trying to sign in.";
export const DELETION_NOTICE = "jurix-account-deleted";

export type DeletionPreview = {
  counts: { matters: number; notes: number; documents: number; research_requests: number; answers: number };
  account: true;
};

export function deletionPreview(token: string | null): Promise<DeletionPreview> {
  return apiRequest("/users/me/deletion-preview", token, { cache: "no-store" });
}

export async function deleteAccount(token: string | null) {
  const response = await apiRequest("/users/me", token, {
    method: "DELETE",
    body: JSON.stringify({ confirmation: "DELETE" }),
  });
  if (response?.deleted !== true) throw new Error(DELETION_UNCONFIRMED);
}

export async function clearPrivateBrowserState() {
  // This checkout persists only the theme, but remove every Jurix-owned key so
  // private drafts/diagnostics added later do not survive account deletion.
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (let index = storage.length - 1; index >= 0; index--) {
      const key = storage.key(index);
      if (key?.startsWith("jurix-") || key?.startsWith("jurix:")) storage.removeItem(key);
    }
  }
  window.dispatchEvent(new Event("jurix-private-state-cleared"));
  // A full navigation after sign-out discards React state and the router cache.
}