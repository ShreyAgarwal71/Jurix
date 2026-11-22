// Form fields of the shared component set (US-03-B-01, T-103). Field gives an input, select or
// textarea its label, hint and error text.

export function Field({
  id,
  label,
  hint,
  error,
  children,
}: {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: React.ReactNode;
}) {
  return (
    <div className="jx-field">
      <label htmlFor={id} className="jx-label">
        {label}
      </label>
      {children}
      {hint && <span className="jx-hint">{hint}</span>}
      {error && <ErrorText>{error}</ErrorText>}
    </div>
  );
}

export function Input({ className = "", ...props }: React.ComponentProps<"input">) {
  return <input className={`jx-input ${className}`} {...props} />;
}

export function Select({ className = "", ...props }: React.ComponentProps<"select">) {
  return <select className={`jx-select ${className}`} {...props} />;
}

export function Textarea({ className = "", ...props }: React.ComponentProps<"textarea">) {
  return <textarea className={`jx-textarea ${className}`} {...props} />;
}

export function Checkbox({
  label,
  hint,
  ...props
}: Omit<React.ComponentProps<"input">, "type"> & { label: string; hint?: string }) {
  return (
    <label className="jx-check">
      <input type="checkbox" {...props} />
      <span>
        <span className="jx-label">{label}</span>
        {hint && <span className="jx-hint" style={{ display: "block" }}>{hint}</span>}
      </span>
    </label>
  );
}

export function ErrorText({ children }: { children: React.ReactNode }) {
  return <span className="jx-error-text">{children}</span>;
}
