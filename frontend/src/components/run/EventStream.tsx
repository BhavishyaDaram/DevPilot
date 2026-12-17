import { describeEvent } from "../../lib/events";
import { clock } from "../../lib/format";
import { cn } from "../../lib/cn";
import type { RunEvent } from "../../types";
import { agentColor } from "./agentMeta";

const ERROR_TYPES = new Set(["run_failed", "loop_coder_error", "publish_failed", "run_stopped", "loop_no_progress", "rejected_by_user"]);

/** Vertical activity feed built from real run events. */
export function EventStream({ events, empty = "No events yet." }: { events: RunEvent[]; empty?: string }) {
  if (events.length === 0) return <p className="py-6 text-center text-sm text-muted">{empty}</p>;
  return (
    <ol className="relative space-y-0.5 before:absolute before:bottom-2 before:left-[5px] before:top-2 before:w-px before:bg-line">
      {events.map((e) => {
        const d = describeEvent(e);
        const color = agentColor(d.agent);
        const bad = ERROR_TYPES.has(e.type);
        return (
          <li key={e.id} className="relative animate-fade-in pl-6">
            <span className={cn("absolute left-0 top-3 h-[11px] w-[11px] rounded-full ring-4 ring-surface", bad ? "bg-bad" : color.dot)} aria-hidden />
            <div className="rounded-md px-2 py-1.5 transition-colors hover:bg-raised/60">
              <div className="flex items-baseline justify-between gap-3">
                <span className={cn("text-xs font-semibold", bad ? "text-bad" : color.text)}>{d.agent}</span>
                <time dateTime={e.created_at} className="code-font shrink-0 text-2xs text-subtle">{clock(e.created_at)}</time>
              </div>
              <p className={cn("break-words text-sm", bad ? "text-bad/90" : "text-fg/90")}>{d.text}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
