import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "../../lib/cn";

export function Card({ className, interactive, ...rest }: HTMLAttributes<HTMLElement> & { interactive?: boolean }) {
  return <section className={cn("min-w-0 rounded-xl border border-line bg-surface shadow-card", interactive && "transition duration-200 hover:-translate-y-0.5 hover:border-line-strong hover:shadow-pop", className)} {...rest} />;
}

export function CardHeader({ title, description, actions, icon, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; icon?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-x-3 gap-y-2 border-b border-line px-4 py-3", className)}>
      <div className="flex min-w-0 items-start gap-2.5">
        {icon && <span className="mt-0.5 text-muted">{icon}</span>}
        <div className="min-w-0">
          <h2 className="text-sm font-semibold tracking-tight">{title}</h2>
          {description && <p className="mt-0.5 text-xs text-muted">{description}</p>}
        </div>
      </div>
      {actions && <div className="flex min-w-0 max-w-full flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export const CardBody = ({ className, ...rest }: HTMLAttributes<HTMLDivElement>) => <div className={cn("p-4", className)} {...rest} />;

/** A label/value row used in definition-style panels. */
export function KV({ k, v, mono }: { k: ReactNode; v: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-line/70 py-2 text-sm last:border-0">
      <dt className="shrink-0 text-muted">{k}</dt>
      <dd className={cn("min-w-0 truncate text-right font-medium", mono && "code-font text-xs")}>{v}</dd>
    </div>
  );
}
