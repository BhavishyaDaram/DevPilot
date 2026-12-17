import type { ReactNode } from "react";
import { AlertTriangle, Inbox, RotateCw } from "lucide-react";
import { cn } from "../../lib/cn";
import { Button } from "./Button";

export const Skeleton = ({ className }: { className?: string }) => <div className={cn("skeleton", className)} aria-hidden />;

export function Spinner({ text = "Loading..." }: { text?: string }) {
  return <p role="status" className="py-8 text-center text-sm text-muted">{text}</p>;
}

export function EmptyState({ icon, title, hint, action, className }: { icon?: ReactNode; title: string; hint?: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center justify-center rounded-xl border border-dashed border-line-strong px-6 py-12 text-center animate-fade-in", className)}>
      <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-raised text-muted ring-1 ring-inset ring-line">{icon ?? <Inbox className="h-5 w-5" />}</div>
      <p className="text-sm font-semibold">{title}</p>
      {hint && <p className="mt-1 max-w-md text-sm text-muted">{hint}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry, compact }: { message: string; onRetry?: () => void; compact?: boolean }) {
  return (
    <div role="alert" className={cn("flex items-start gap-3 rounded-xl border border-bad/30 bg-bad/5 text-sm", compact ? "p-3" : "p-4")}>
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-bad" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="break-words text-fg">{message}</p>
        {onRetry && <Button variant="secondary" size="sm" className="mt-3" icon={<RotateCw className="h-3.5 w-3.5" />} onClick={onRetry}>Try again</Button>}
      </div>
    </div>
  );
}

/** Shows an error (with retry) or a skeleton until the first data arrives, then the children. */
export function Async({ state, skeleton, children }: { state: { data: unknown; error: string | null; loading: boolean; reload: () => void }; skeleton?: ReactNode; children: ReactNode }) {
  if (state.error && state.data === null) return <ErrorState message={state.error} onRetry={state.reload} />;
  if (state.loading && state.data === null) return <>{skeleton ?? <Spinner />}</>;
  return <>{children}</>;
}

export function Notice({ tone = "info", children, icon }: { tone?: "info" | "warn" | "ok" | "bad"; children: ReactNode; icon?: ReactNode }) {
  const t = { info: "border-info/30 bg-info/5", warn: "border-warn/30 bg-warn/5", ok: "border-ok/30 bg-ok/5", bad: "border-bad/30 bg-bad/5" }[tone];
  return <div className={cn("flex items-start gap-3 rounded-lg border p-3 text-sm", t)}>{icon && <span className="mt-0.5 shrink-0">{icon}</span>}<div className="min-w-0 flex-1">{children}</div></div>;
}
