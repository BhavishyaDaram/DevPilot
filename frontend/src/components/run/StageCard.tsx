import { useState } from "react";
import { ChevronDown, Wrench } from "lucide-react";
import { cn } from "../../lib/cn";
import { PHASE_LABELS } from "../../lib/events";
import { clock, duration } from "../../lib/format";
import type { StageRecord } from "../../types";
import { Badge } from "../ui";
import { agentColor } from "./agentMeta";

const TOOL_BAD = new Set(["error", "failed", "rejected"]);

/** One recorded stage execution with its tool calls, summaries, tokens and errors. Expands on click. */
export function StageCard({ stage: st, defaultOpen }: { stage: StageRecord; defaultOpen?: boolean }) {
  const hasDetail = Boolean(st.input_summary || st.output_summary || st.error || st.tool_calls?.length);
  const [open, setOpen] = useState(defaultOpen ?? (Boolean(st.error) || st.status === "running"));
  const color = agentColor(st.agent);
  const badge = st.status === "completed" ? "passed" : st.status === "stopped" ? "failed" : st.status;
  return (
    <div className={cn("overflow-hidden rounded-lg border bg-surface transition-colors", st.error ? "border-bad/30" : "border-line", st.status === "running" && "border-info/40")}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} disabled={!hasDetail} className="flex w-full items-center gap-3 px-3.5 py-3 text-left transition-colors enabled:hover:bg-raised/50">
        <span className={cn("h-2 w-2 shrink-0 rounded-full", color.dot, st.status === "running" && "animate-pulse")} aria-hidden />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <span className="text-sm font-medium">{PHASE_LABELS[st.step] ?? st.step}</span>
            <span className={cn("text-xs font-medium", color.text)}>{st.agent}</span>
            <Badge status={badge} />
            {st.attempt > 1 && <span className="rounded-full bg-warn/10 px-2 py-0.5 text-2xs font-medium text-warn ring-1 ring-inset ring-warn/25">attempt {st.attempt}</span>}
          </div>
          <p className="mt-0.5 text-2xs text-subtle"><span className="code-font">{clock(st.started_at)}{st.finished_at ? ` → ${clock(st.finished_at)}` : ""}</span>{st.tokens?.calls > 0 && <span className="ml-3">tokens {st.tokens.input.toLocaleString()} in / {st.tokens.output.toLocaleString()} out</span>}{st.tool_calls?.length > 0 && <span className="ml-3">{st.tool_calls.length} tool {st.tool_calls.length === 1 ? "call" : "calls"}</span>}</p>
        </div>
        <span className="code-font shrink-0 text-xs font-medium text-muted">{duration(st.duration_seconds)}</span>
        {hasDetail && <ChevronDown className={cn("h-4 w-4 shrink-0 text-subtle transition-transform duration-200", open && "rotate-180")} aria-hidden />}
      </button>
      {open && hasDetail && (
        <div className="animate-fade-in space-y-3 border-t border-line bg-raised/30 px-3.5 py-3 text-xs">
          {st.input_summary && <div><p className="mb-0.5 font-semibold text-subtle">INPUT</p><p className="break-words text-muted">{st.input_summary}</p></div>}
          {st.output_summary && <div><p className="mb-0.5 font-semibold text-subtle">OUTPUT</p><p className="break-words text-fg/90">{st.output_summary}</p></div>}
          {st.error && <div className="rounded-md border border-bad/30 bg-bad/5 p-2.5"><p className="mb-0.5 font-semibold text-bad">ERROR</p><p className="break-words text-bad/90">{st.error}</p></div>}
          {st.tool_calls?.length > 0 && (
            <div>
              <p className="mb-1.5 flex items-center gap-1.5 font-semibold text-subtle"><Wrench className="h-3 w-3" />TOOL CALLS</p>
              <ul className="space-y-1">
                {st.tool_calls.map((tc, i) => (
                  <li key={i} className="code-font flex flex-wrap items-baseline gap-x-2 rounded-md bg-[rgb(var(--code-bg))] px-2.5 py-1.5 text-[11px]">
                    <span className={TOOL_BAD.has(tc.status) ? "text-bad" : "text-ok"}>{tc.status}</span>
                    <span className="font-semibold">{tc.tool}</span>
                    <span className="text-subtle">{duration(tc.duration_seconds)}</span>
                    {tc.detail && <span className="min-w-0 break-all text-muted">{tc.detail}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
