export type FailureContext = {
  code: string | null;
  request_id: string | null;
  occurred_at: string;
};

// Per tab, so the failure survives the reload that error messages suggest and
// is gone when the tab closes. Account deletion removes every "jurix:" key.
const STORAGE_KEY = "jurix:last-failure";

let lastFailure: FailureContext | null = null;

export function recordFailure(
  code: string | null,
  requestId: string | null,
): void {
  // Keep diagnostics in this browser session, never shared server memory.
  if (typeof window === "undefined") return;

  lastFailure = {
    code,
    request_id: requestId,
    occurred_at: new Date().toISOString(),
  };

  // Storage can be switched off; the record then lives only for this page load.
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(lastFailure));
  } catch {}
}

function isTextOrNull(value: unknown): boolean {
  return typeof value === "string" || value === null;
}

function readStoredFailure(): FailureContext | null {
  try {
    const stored = sessionStorage.getItem(STORAGE_KEY);

    if (stored === null) return null;

    const value: unknown = JSON.parse(stored);

    if (
      typeof value === "object" &&
      value !== null &&
      "code" in value &&
      "request_id" in value &&
      "occurred_at" in value &&
      isTextOrNull(value.code) &&
      isTextOrNull(value.request_id) &&
      typeof value.occurred_at === "string"
    ) {
      // Copy only the three fields, whatever else the stored text held.
      return {
        code: value.code as string | null,
        request_id: value.request_id as string | null,
        occurred_at: value.occurred_at,
      };
    }
  } catch {}

  // Unreadable or wrongly shaped: drop it so it is not read again.
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {}

  return null;
}

export function getLastFailure(): FailureContext | null {
  if (typeof window === "undefined") return null;

  if (lastFailure === null) lastFailure = readStoredFailure();

  return lastFailure === null ? null : { ...lastFailure };
}

export function clearLastFailure(): void {
  lastFailure = null;

  if (typeof window === "undefined") return;

  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {}
}
