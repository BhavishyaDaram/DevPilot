import { useState } from "react";
import type { DayBucket } from "../../lib/stats";

/** Stacked daily bars (completed / failed / in progress). Columns are keyboard-focusable and announce their values. */
export function ActivityChart({ data }: { data: DayBucket[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(4, ...data.map((d) => d.total));
  const ticks = [max, Math.round(max / 2), 0];
  const h = hover !== null ? data[hover] : null;

  return (
    <div className="relative">
      <div className="flex h-44 gap-2">
        <div className="flex flex-col justify-between pb-6 text-2xs tabular-nums text-subtle" aria-hidden>{ticks.map((t, i) => <span key={i}>{t}</span>)}</div>
        <div className="relative min-w-0 flex-1">
          <div className="absolute inset-x-0 top-0 flex h-[calc(100%-1.5rem)] flex-col justify-between" aria-hidden>
            {ticks.map((_, i) => <div key={i} className="border-t border-dashed border-line" />)}
          </div>
          <div className="relative flex h-full items-end gap-1 sm:gap-1.5">
            {data.map((d, i) => (
              <button key={d.key} type="button" className="group flex h-full min-w-0 flex-1 flex-col justify-end rounded-sm focus-visible:outline-offset-0"
                onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(i)} onBlur={() => setHover(null)}
                aria-label={`${d.label}: ${d.completed} completed, ${d.failed} failed, ${d.inProgress} in progress`}>
                <div className="flex h-[calc(100%-1.5rem)] w-full flex-col justify-end">
                  <div className="flex w-full flex-col-reverse overflow-hidden rounded-t-[3px] transition-[height] duration-500 ease-out group-hover:brightness-125" style={{ height: `${(d.total / max) * 100}%` }}>
                    <div className="bg-ok transition-[flex-grow] duration-500" style={{ flexGrow: d.completed }} />
                    <div className="bg-accent transition-[flex-grow] duration-500" style={{ flexGrow: d.inProgress }} />
                    <div className="bg-bad transition-[flex-grow] duration-500" style={{ flexGrow: d.failed }} />
                  </div>
                  {d.total === 0 && <div className="h-px w-full bg-line-strong" />}
                </div>
                <span className="mt-1.5 h-4 truncate text-center text-2xs text-subtle">{(data.length - 1 - i) % 2 === 0 || data.length <= 8 ? d.label : ""}</span>
              </button>
            ))}
          </div>
          {h && hover !== null && (
            <div className="pointer-events-none absolute top-0 z-10 w-40 -translate-x-1/2 animate-fade-in rounded-lg border border-line-strong bg-overlay p-2.5 text-xs shadow-pop" style={{ left: `clamp(5rem, ${((hover + 0.5) / data.length) * 100}%, calc(100% - 5rem))` }}>
              <p className="mb-1.5 font-medium">{h.label}</p>
              <p className="flex justify-between"><span className="text-muted"><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-ok" />Completed</span>{h.completed}</p>
              <p className="flex justify-between"><span className="text-muted"><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-bad" />Failed</span>{h.failed}</p>
              <p className="flex justify-between"><span className="text-muted"><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-accent" />In progress</span>{h.inProgress}</p>
            </div>
          )}
        </div>
      </div>
      <div className="mt-2 flex gap-4 pl-8 text-2xs text-muted">
        <span><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-ok" />Completed</span>
        <span><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-accent" />In progress / approval</span>
        <span><i className="mr-1.5 inline-block h-2 w-2 rounded-sm bg-bad" />Failed</span>
      </div>
    </div>
  );
}
