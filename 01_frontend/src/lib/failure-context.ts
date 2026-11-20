export type FailureContext = {
  code: string | null;
  request_id: string | null;
  occurred_at: string;
};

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
}

export function getLastFailure(): FailureContext | null {
  if (typeof window === "undefined" || lastFailure === null) {
    return null;
  }

  return { ...lastFailure };
}

export function clearLastFailure(): void {
  lastFailure = null;
}