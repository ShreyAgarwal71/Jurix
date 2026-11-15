import Link from "next/link";

// Buttons and links of the shared component set (US-03-B-01, T-103).

type Variant = "default" | "primary" | "danger" | "ghost";

function buttonClass(variant: Variant, small: boolean, className = "") {
  return ["jx-btn", variant === "default" ? "" : `jx-btn-${variant}`, small ? "jx-btn-sm" : "", className]
    .filter(Boolean)
    .join(" ");
}

export function Button({
  variant = "default",
  small = false,
  className,
  type = "button",
  ...props
}: React.ComponentProps<"button"> & { variant?: Variant; small?: boolean }) {
  return <button type={type} className={buttonClass(variant, small, className)} {...props} />;
}

export function ButtonLink({
  variant = "default",
  small = false,
  className,
  ...props
}: React.ComponentProps<typeof Link> & { variant?: Variant; small?: boolean }) {
  return <Link className={buttonClass(variant, small, className)} {...props} />;
}

export function TextLink({ className = "", ...props }: React.ComponentProps<typeof Link>) {
  return <Link className={`jx-link ${className}`} {...props} />;
}
