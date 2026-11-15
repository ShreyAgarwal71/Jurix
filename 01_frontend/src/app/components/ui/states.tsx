import Link from "next/link";

// Empty, loading and error states of the shared component set (US-03-B-01, T-103).

export function EmptyState({ sentence, action, href }: { sentence: string; action?: string; href?: string }) {
  return (
    <div className="jx-empty">
      <p>{sentence}</p>
      {action && href && (
        <Link href={href} className="jx-btn jx-btn-primary">
          {action}
        </Link>
      )}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <p className="jx-loading" role="status">
      <span className="jx-spinner" aria-hidden="true" />
      {label}
    </p>
  );
}

export function ErrorMessage({
  message,
  reference,
  onRetry,
}: {
  message: string;
  reference?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="jx-callout jx-callout-danger" role="alert">
      <div>
        <strong>{message}</strong>
        {onRetry && (
          <button type="button" className="jx-btn jx-btn-sm" onClick={onRetry}>
            Try again
          </button>
        )}
        {reference && <p className="jx-reference">Reference: {reference}</p>}
      </div>
    </div>
  );
}
