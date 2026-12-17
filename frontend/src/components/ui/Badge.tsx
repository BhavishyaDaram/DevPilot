import type { ReactNode } from "react";
import { cn } from "../../lib/cn";
import { label as labelOf, statusTone, type Tone } from "../../lib/format";

const TONE: Record<Tone, { box: string; dot: string }> = {
  green: { box: "bg-ok/10 text-ok ring-ok/25", dot: "bg-ok" },
  red: { box: "bg-bad/10 text-bad ring-bad/25", dot: "bg-bad" },
  amber: { box: "bg-warn/10 text-warn ring-warn/25", dot: "bg-warn" },
  blue: { box: "bg-info/10 text-info ring-info/25", dot: "bg-info" },
  slate: { box: "bg-raised text-muted ring-line-strong", dot: "bg-subtle" },
};

/** Status badge. `status` is the raw backend value; it is humanised and coloured automatically. */
export function Badge({ status, tone, children, pulse, className }: { status: string; tone?: Tone; children?: ReactNode; pulse?: boolean; className?: string }) {
  const t = tone ?? statusTone(status);
  const live = pulse ?? (status === "running" || status === "indexing" || status === "queued");
  return (
    <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-0.5 text-2xs font-medium capitalize ring-1 ring-inset", TONE[t].box, className)}>
      <span className={cn("h-1.5 w-1.5 rounded-full", TONE[t].dot, live && "animate-pulse")} aria-hidden />
      {children ?? labelOf(status)}
    </span>
  );
}

export function Pill({ children, className }: { children: ReactNode; className?: string }) {
  return <span className={cn("inline-flex items-center gap-1 rounded-md bg-raised px-1.5 py-0.5 text-2xs font-medium text-muted ring-1 ring-inset ring-line", className)}>{children}</span>;
}
