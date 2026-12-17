import { Check, ClipboardList, Code2, Download, FlaskConical, GitBranch, Loader2, ScanSearch, ShieldCheck, UserCheck, X, type LucideIcon } from "lucide-react";
import { cn } from "../../lib/cn";
import { PHASES, PHASE_LABELS, stageProgressState } from "../../lib/events";
import { duration } from "../../lib/format";
import type { RunView } from "../../types";

const ICON: Record<(typeof PHASES)[number], LucideIcon> = { acquire: Download, analyze: ScanSearch, plan: ClipboardList, branch: GitBranch, code: Code2, validate: FlaskConical, review: ShieldCheck, approval: UserCheck };
const STATE_CLS = {
  done: "bg-ok/15 text-ok ring-ok/40",
  active: "bg-info/15 text-info ring-info/60 animate-pulse-ring",
  failed: "bg-bad/15 text-bad ring-bad/50",
  todo: "bg-raised text-subtle ring-line",
} as const;

interface Node { step: (typeof PHASES)[number]; label: string; state: keyof typeof STATE_CLS; sub: string; badge: string }

function nodes(run: RunView): Node[] {
  const s = run.state;
  const stages = s.stages ?? [];
  return PHASES.map((p, i) => {
    const matches = stages.filter((x) => x.step === p);
    const latest = matches[matches.length - 1];
    let badge = "";
    if (p === "validate" && s.retries_used > 0) badge = `${s.retries_used} ${s.retries_used === 1 ? "retry" : "retries"}`;
    else if (p === "review" && s.review_rounds > 0) badge = `${s.review_rounds} rework`;
    else if (matches.length > 1) badge = `${matches.length} attempts`;
    return { step: p, label: PHASE_LABELS[p], state: stageProgressState(run.phase, run.status, i, stages), sub: latest ? (latest.status === "running" ? "running" : duration(latest.duration_seconds)) : "", badge };
  });
}

function Glyph({ n }: { n: Node }) {
  const Icon = ICON[n.step];
  return (
    <span className={cn("relative flex h-10 w-10 shrink-0 items-center justify-center rounded-full ring-1 ring-inset transition-all duration-300", STATE_CLS[n.state])}>
      {n.state === "done" ? <Check className="h-4 w-4" /> : n.state === "failed" ? <X className="h-4 w-4" /> : n.state === "active" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Icon className="h-4 w-4" />}
    </span>
  );
}

/** Workflow progression driven entirely by the run's real phase, status and recorded stages. */
export function WorkflowGraph({ run }: { run: RunView }) {
  const list = nodes(run);
  const describe = (n: Node) => `${n.label}: ${n.state === "todo" ? "pending" : n.state === "done" ? "completed" : n.state}`;
  return (
    <>
      {/* Wide screens: horizontal graph */}
      <ol className="hidden items-start xl:flex" aria-label="Workflow progress">
        {list.map((n, i) => (
          <li key={n.step} className="flex flex-1 items-start" aria-label={describe(n)}>
            <div className="flex w-full min-w-0 flex-col items-center text-center">
              <div className="flex w-full items-center">
                <div className={cn("h-0.5 flex-1 rounded-full transition-colors duration-500", i === 0 ? "bg-transparent" : list[i - 1].state === "done" ? "bg-ok/60" : "bg-line")} />
                <Glyph n={n} />
                <div className={cn("h-0.5 flex-1 rounded-full transition-colors duration-500", i === list.length - 1 ? "bg-transparent" : n.state === "done" ? "bg-ok/60" : "bg-line")} />
              </div>
              <p className={cn("mt-2.5 px-1 text-xs font-medium leading-tight", n.state === "todo" ? "text-subtle" : "text-fg")}>{n.label}</p>
              <p className="mt-0.5 h-4 text-2xs text-subtle">{n.sub}</p>
              {n.badge && <span className="mt-1 rounded-full bg-warn/10 px-2 py-0.5 text-2xs font-medium text-warn ring-1 ring-inset ring-warn/25">{n.badge}</span>}
            </div>
          </li>
        ))}
      </ol>
      {/* Narrow screens: vertical stepper */}
      <ol className="xl:hidden" aria-label="Workflow progress">
        {list.map((n, i) => (
          <li key={n.step} className="relative flex gap-3 pb-4 last:pb-0" aria-label={describe(n)}>
            {i < list.length - 1 && <span className={cn("absolute left-5 top-10 -ml-px h-[calc(100%-2.5rem)] w-0.5 rounded-full", n.state === "done" ? "bg-ok/60" : "bg-line")} aria-hidden />}
            <Glyph n={n} />
            <div className="min-w-0 pt-1.5">
              <p className={cn("text-sm font-medium", n.state === "todo" && "text-subtle")}>{n.label}</p>
              <p className="flex flex-wrap items-center gap-2 text-xs text-subtle">{n.sub}{n.badge && <span className="rounded-full bg-warn/10 px-2 py-0.5 text-2xs font-medium text-warn ring-1 ring-inset ring-warn/25">{n.badge}</span>}</p>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}
