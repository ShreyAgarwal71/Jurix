export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  code?: string;
  rules: string[];
  constructor(message: string, status: number, code?: string, rules: string[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.rules = rules;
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

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
  });
  // A proxy or crash may return non-JSON; preserve a useful HTTP error.
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    throw new ApiError(
      body?.error?.message || "The request failed. Please try again.",
      response.status,
      body?.error?.code,
      body?.error?.rules ?? [],
    );
  }
  return body;
}
