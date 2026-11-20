"use client";

import { ApiError } from "@/lib/api";

type Props = {
  error: unknown;
  onRetry?: () => void;
  retrying?: boolean;
  messageClassName?: string;
};

export function ErrorNotice({
  error,
  onRetry,
  retrying = false,
  messageClassName = "text-red-700 dark:text-red-300",
}: Props) {
  if (error === null || error === undefined || error === "") return null;

  const apiError = error instanceof ApiError ? error : null;

  const message =
    error instanceof Error
      ? error.message
      : typeof error === "string"
        ? error
        : "The action could not be completed. Return to the page and try again.";

  return (
    <div className="space-y-2 rounded-lg border p-4">
      <p role="alert" className={messageClassName}>
        {message}
      </p>

      {apiError?.retryable && onRetry && (
        <button
          type="button"
          onClick={onRetry}
          disabled={retrying}
          className="min-h-11 rounded-lg border px-4 py-2 font-semibold disabled:opacity-50"
        >
          {retrying ? "Retrying…" : "Try again"}
        </button>
      )}

      {apiError && (
        <p className="break-words text-sm">
          Reference: {apiError.code ?? "unavailable"}, request{" "}
          {apiError.requestId ?? "unavailable"}
        </p>
      )}
    </div>
  );
}
