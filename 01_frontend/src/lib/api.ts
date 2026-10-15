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

export async function apiRequest(path: string, token?: string | null, options: RequestInit = {}) {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  // A proxy or crash can return a body that is not JSON; that must not hide the status.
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