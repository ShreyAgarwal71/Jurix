"use client";

import { useAuth } from "@clerk/nextjs";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  captureReportContext,
  REPORTS_CHANGED,
  sendProblemReport,
  type ReportContext,
} from "@/lib/problem-reports";
import { historyTime } from "@/lib/research-history";
import { Dialog } from "./ui";
import { ErrorNotice } from "./error-notice";

export function ReportProblemButton() {
  const { userId } = useAuth();

  return <ReportForm key={userId ?? "signed-out"} />;
}

function ReportForm() {
  const { getToken, isLoaded, isSignedIn } = useAuth();
  const [context, setContext] = useState<ReportContext | null>(null);
  const [description, setDescription] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [reference, setReference] = useState<string | null>(null);
  const mounted = useRef(false);
  const working = useRef(false);

  useEffect(() => {
    mounted.current = true;

    return () => {
      mounted.current = false;
    };
  }, []);

  function open() {
    if (working.current) return;

    setContext(captureReportContext());
    setDescription("");
    setFieldError("");
    setError(null);
    setReference(null);
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();

    if (!context || !isLoaded || !isSignedIn || working.current) return;

    const length = Array.from(description.trim()).length;

    if (length < 10 || length > 2000) {
      setFieldError("Description must be between 10 and 2,000 characters.");
      return;
    }

    working.current = true;
    setBusy(true);
    setError(null);
    setFieldError("");

    try {
      const token = await getToken();

      if (!mounted.current) return;

      const result = await sendProblemReport(token, context, description);

      if (!mounted.current) return;

      setReference(result.reference);
      window.dispatchEvent(new Event(REPORTS_CHANGED));
    } catch (value) {
      if (mounted.current) {
        setError(
          value instanceof Error
            ? value
            : new Error("Your report could not be sent. Try again."),
        );
      }
    } finally {
      working.current = false;

      if (mounted.current) setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="jx-btn jx-btn-sm" onClick={open}>
        Report a problem
      </button>

      {!context && reference && (
        <p role="status">Report sent. Reference {reference}.</p>
      )}

      {!context && <ErrorNotice error={error} />}

      {context && (
        <Dialog open onClose={() => setContext(null)} title="Report a problem">
          {reference ? (
            <>
              <p role="status">Report sent. Reference {reference}.</p>

              <button
                type="button"
                className="jx-btn"
                onClick={() => setContext(null)}
              >
                Close
              </button>
            </>
          ) : (
            <form className="jx-stack" onSubmit={submit} noValidate>
              <p>Review the context below, then describe what went wrong.</p>

              <dl className="jx-stack-sm jx-small">
                <div>
                  <dt>Page address</dt>
                  <dd className="break-words">{context.page_address}</dd>
                </div>

                <div>
                  <dt>Time</dt>
                  <dd>
                    <time dateTime={context.occurred_at}>
                      {historyTime(context.occurred_at)}
                    </time>
                  </dd>
                </div>

                <div>
                  <dt>Browser</dt>
                  <dd className="break-words">
                    {context.browser || "Unavailable"}
                  </dd>
                </div>

                <div>
                  <dt>Last failed request code</dt>
                  <dd>{context.last_failure?.code ?? "None recorded"}</dd>
                </div>

                <div>
                  <dt>Last failed request ID</dt>
                  <dd className="break-words">
                    {context.last_failure?.request_id ?? "None recorded"}
                  </dd>
                </div>

                <div>
                  <dt>Last failed request time</dt>
                  <dd>
                    {context.last_failure ? (
                      <time dateTime={context.last_failure.occurred_at}>
                        {historyTime(context.last_failure.occurred_at)}
                      </time>
                    ) : (
                      "None recorded"
                    )}
                  </dd>
                </div>
              </dl>

              <div className="jx-field">
                <label htmlFor="problem-description" className="jx-label">
                  Description
                </label>

                <textarea
                  id="problem-description"
                  className="jx-textarea"
                  value={description}
                  rows={5}
                  disabled={busy}
                  aria-invalid={Boolean(fieldError)}
                  aria-describedby="problem-description-help"
                  onChange={(event) => {
                    setDescription(event.target.value);
                    setFieldError("");
                  }}
                />

                <span id="problem-description-help" className="jx-hint">
                  {Array.from(description.trim()).length}/2,000 characters; at
                  least 10 required.
                </span>
              </div>

              {fieldError && (
                <p role="alert" className="jx-error-text">
                  {fieldError}
                </p>
              )}

              <ErrorNotice error={error} />

              {isLoaded && !isSignedIn && (
                <Link href="/authentication/sign-in" className="jx-link">
                  Sign in to send a problem report
                </Link>
              )}

              <div className="jx-actions">
                <button
                  type="button"
                  className="jx-btn"
                  disabled={busy}
                  onClick={() => setContext(null)}
                >
                  Cancel
                </button>

                <button
                  type="submit"
                  className="jx-btn jx-btn-primary"
                  disabled={busy || !isLoaded || !isSignedIn}
                >
                  {busy ? "Sending…" : "Send report"}
                </button>
              </div>
            </form>
          )}
        </Dialog>
      )}
    </>
  );
}
