import type { ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "../../lib/cn";
import { Card } from "./Card";
import { Skeleton } from "./Feedback";

export function PageHeader({ title, description, actions, eyebrow }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; eyebrow?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div className="min-w-0">
        {eyebrow && <div className="mb-1.5 text-xs font-medium text-accent">{eyebrow}</div>}
        <h1 className="truncate text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 max-w-2xl text-sm text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

export function StatCard({ label, value, icon, hint, to, loading, tone, trend }: {
  label: string; value: ReactNode; icon?: ReactNode; hint?: ReactNode; to?: string; loading?: boolean; tone?: "accent" | "ok" | "warn" | "bad"; trend?: "up" | "down";
}) {
  const body = (
    <Card interactive={Boolean(to)} className="h-full p-4">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-muted">{label}</p>
        {icon && <span className={cn("flex h-7 w-7 items-center justify-center rounded-md bg-raised ring-1 ring-inset ring-line", tone === "accent" && "text-accent", tone === "ok" && "text-ok", tone === "warn" && "text-warn", tone === "bad" && "text-bad", !tone && "text-muted")}>{icon}</span>}
      </div>
      {loading ? <Skeleton className="mt-3 h-8 w-16" /> : <p className="mt-2 flex items-baseline gap-2 text-3xl font-semibold tabular-nums tracking-tight">{value}{trend && (trend === "up" ? <ArrowUpRight className="h-4 w-4 text-ok" /> : <ArrowDownRight className="h-4 w-4 text-bad" />)}</p>}
      {hint && <p className="mt-1 text-xs text-subtle">{hint}</p>}
    </Card>
  );
  return to ? <Link to={to} className="block rounded-xl focus-visible:outline-offset-4">{body}</Link> : body;
}
