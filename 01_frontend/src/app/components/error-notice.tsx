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
  messageClassName = "",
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
    <div className="jx-callout jx-callout-danger">
      <div>
        <p role="alert" className={`jx-callout-title ${messageClassName}`.trim()}>
          {message}
        </p>

        {apiError?.retryable && onRetry && (
          <button
            type="button"
            onClick={onRetry}
            disabled={retrying}
            className="jx-btn jx-btn-sm"
          >
            {retrying ? "Retrying…" : "Try again"}
          </button>
        )}

        <ErrorReference error={error} />
      </div>
    </div>
  );
}

// The line users quote in a problem report. Exported so a page that shows its own message
// (a not-found card) can keep the reference without repeating the server's sentence.
export function ErrorReference({ error }: { error: unknown }) {
  if (!(error instanceof ApiError)) return null;
  return (
    <p className="jx-reference wrap-break-word">
      Reference: {error.code ?? "unavailable"}, request{" "}
      {error.requestId ?? "unavailable"}
    </p>
  );
}
