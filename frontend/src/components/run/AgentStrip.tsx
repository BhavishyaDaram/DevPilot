import { Check, ChevronRight, Loader2, RotateCw, X } from "lucide-react";
import type { AgentStatus } from "../../lib/agents";
import { cn } from "../../lib/cn";
import { duration } from "../../lib/format";
import { AGENT_META, STATE_META } from "./agentMeta";

function StateIcon({ state }: { state: AgentStatus["state"] }) {
  if (state === "running") return <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden />;
  if (state === "retrying") return <RotateCw className="h-3.5 w-3.5 animate-spin" aria-hidden />;
  if (state === "completed") return <Check className="h-3.5 w-3.5" aria-hidden />;
  if (state === "failed") return <X className="h-3.5 w-3.5" aria-hidden />;
  return <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />;
}

/** The five specialised agents and their real, backend-reported state. */
export function AgentStrip({ agents, compact }: { agents: AgentStatus[]; compact?: boolean }) {
  return (
    <ol className={cn("grid gap-3", compact ? "grid-cols-2 sm:grid-cols-5" : "sm:grid-cols-2 xl:flex xl:items-stretch xl:gap-0")}>
      {agents.map((a, i) => {
        const meta = AGENT_META[a.name];
        const st = STATE_META[a.state];
        const live = a.state === "running" || a.state === "retrying";
        return (
          <li key={a.name} className="flex xl:flex-1 xl:items-stretch">
            <div className={cn("relative flex w-full flex-col overflow-hidden rounded-xl border bg-surface p-3.5 transition-all duration-300", a.state === "pending" ? "border-line opacity-80" : "border-line-strong", live && "shadow-glow", a.state === "failed" && "border-bad/40")}
              aria-label={`${a.name}: ${st.label}${a.attempts > 1 ? `, ${a.attempts} attempts` : ""}`}>
              {live && <span className="absolute inset-x-0 top-0 h-0.5 animate-pulse bg-gradient-to-r from-transparent via-info to-transparent" aria-hidden />}
              <div className="flex items-center justify-between gap-2">
                <span className={cn("flex h-8 w-8 items-center justify-center rounded-lg bg-raised ring-1 ring-inset transition-colors duration-300", st.ring, st.text)}><meta.icon className="h-4 w-4" aria-hidden /></span>
                <span className={cn("flex items-center gap-1 text-2xs font-semibold uppercase tracking-wide transition-colors duration-300", st.text)}><StateIcon state={a.state} />{st.label}</span>
              </div>
              <p className="mt-3 text-sm font-semibold">{a.name}</p>
              <p className="text-xs text-subtle">{a.note || meta.blurb}</p>
              {!compact && (
                <>
                  <div className="mt-3 flex items-center gap-3 text-2xs text-muted">
                    <span>{a.attempts > 0 ? `${a.attempts} ${a.attempts === 1 ? "run" : "runs"}` : "no runs"}</span>
                    {a.durationSeconds !== null && <span>{duration(a.durationSeconds)}</span>}
                  </div>
                  {a.summary && <p className="mt-2 line-clamp-3 break-words text-xs text-muted" title={a.summary}>{a.summary}</p>}
                </>
              )}
            </div>
            {i < agents.length - 1 && !compact && <div className="hidden items-center px-1 text-subtle xl:flex" aria-hidden><ChevronRight className="h-4 w-4" /></div>}
          </li>
        );
      })}
    </ol>
  );
}
