import { forwardRef, type AnchorHTMLAttributes, type ButtonHTMLAttributes, type ReactNode } from "react";
import { Link, type LinkProps } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { cn } from "../../lib/cn";
import { Tooltip } from "./Tooltip";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "success";
type Size = "sm" | "md" | "lg";

const VARIANT: Record<Variant, string> = {
  primary: "bg-accent text-accent-fg shadow-[0_1px_0_0_rgb(255_255_255/.18)_inset,0_6px_16px_-8px_rgb(var(--accent)/.8)] hover:brightness-110 active:brightness-95",
  secondary: "bg-surface text-fg ring-1 ring-inset ring-line-strong hover:bg-raised active:bg-overlay",
  ghost: "text-muted hover:bg-raised hover:text-fg",
  danger: "bg-bad/10 text-bad ring-1 ring-inset ring-bad/30 hover:bg-bad/20",
  success: "bg-ok text-accent-fg hover:brightness-110",
};
const SIZE: Record<Size, string> = { sm: "h-8 gap-1.5 px-2.5 text-xs", md: "h-9 gap-2 px-3.5 text-sm", lg: "h-11 gap-2 px-5 text-sm" };

export const buttonClass = (variant: Variant = "primary", size: Size = "md", extra?: string): string =>
  cn("inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap rounded-md font-medium transition duration-150 disabled:pointer-events-none disabled:opacity-50", VARIANT[variant], SIZE[size], extra);

interface BtnProps extends ButtonHTMLAttributes<HTMLButtonElement> { variant?: Variant; size?: Size; loading?: boolean; icon?: ReactNode }

export const Button = forwardRef<HTMLButtonElement, BtnProps>(function Button({ variant = "primary", size = "md", loading, icon, className, children, disabled, type = "button", ...rest }, ref) {
  return (
    <button ref={ref} type={type} disabled={disabled || loading} aria-busy={loading || undefined} className={buttonClass(variant, size, className)} {...rest}>
      {loading ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

/** Router link styled as a button. */
export function ButtonLink({ variant = "primary", size = "md", icon, className, children, ...rest }: LinkProps & { variant?: Variant; size?: Size; icon?: ReactNode }) {
  return <Link className={buttonClass(variant, size, className)} {...rest}>{icon}{children}</Link>;
}

/** External link styled as a button (always opens safely in a new tab). */
export function ExternalButton({ variant = "secondary", size = "sm", icon, className, children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { variant?: Variant; size?: Size; icon?: ReactNode }) {
  return <a target="_blank" rel="noreferrer noopener" className={buttonClass(variant, size, className)} {...rest}>{children}{icon}</a>;
}

export function IconButton({ label, tooltip = true, className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string; tooltip?: boolean }) {
  const btn = (
    <button type="button" aria-label={label} className={cn("inline-flex h-9 w-9 items-center justify-center rounded-md text-muted transition duration-150 hover:bg-raised hover:text-fg disabled:opacity-50", className)} {...rest}>{children}</button>
  );
  return tooltip ? <Tooltip content={label}>{btn}</Tooltip> : btn;
}
