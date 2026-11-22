import { recordFailure } from "@/lib/failure-context";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type ErrorMetadata = {
  retryable?: boolean;
  requestId?: string | null;
};

export class ApiError extends Error {
  status: number;
  code?: string;
  rules: string[];
  retryable: boolean;
  requestId: string | null;

  constructor(
    message: string,
    status: number,
    code?: string,
    rules: string[] = [],
    metadata: ErrorMetadata = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.rules = rules;
    this.retryable = metadata.retryable ?? false;
    this.requestId = metadata.requestId ?? null;
  }
}

export async function apiRequest(
  path: string,
  token?: string | null,
  options: RequestInit = {},
) {
  const headers = new Headers(options.headers);

  const isFormData =
    typeof FormData !== "undefined" &&
    options.body instanceof FormData;

  if (isFormData) {
    headers.delete("Content-Type");
  } else if (!headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;

  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers,
    });
  } catch (error) {
    // Cancellation is intentional, not a failed connection.
    if (
      options.signal?.aborted ||
      (error instanceof Error && error.name === "AbortError")
    ) {
      throw error;
    }

    recordFailure("network_error", null);

    throw new ApiError(
      "Jurix could not be reached. Check your connection and try again.",
      0,
      "network_error",
      [],
      { retryable: true },
    );
  }

  // A proxy or server failure may return HTML instead of JSON.
  const body = await response.json().catch(() => null);

  if (!response.ok) {
    const code =
      typeof body?.error?.code === "string"
        ? body.error.code
        : undefined;

    const requestId =
      typeof body?.request_id === "string"
        ? body.request_id
        : null;

    const retryable =
      typeof body?.error?.retryable === "boolean"
        ? body.error.retryable
        : [429, 502, 503, 504].includes(response.status);

    const message =
      typeof body?.error?.message === "string" &&
      body.error.message.trim()
        ? body.error.message
        : retryable
          ? "The request could not be completed. Try again."
          : "The request could not be completed. Return to the page and check your input.";

    const rules: string[] = Array.isArray(body?.error?.rules)
      ? body.error.rules.filter(
          (rule: unknown): rule is string => typeof rule === "string",
        )
      : [];

    recordFailure(code ?? null, requestId);

    throw new ApiError(
      message,
      response.status,
      code,
      rules,
      { retryable, requestId },
    );
  }

  return body;
}