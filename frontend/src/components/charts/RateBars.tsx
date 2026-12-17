import { ci as ciText, pct } from "../../lib/format";

export interface RateItem {
  label: string;
  /** 0..1, or null when the metric was not measured (rendered as "n/a", never as 0). */
  value: number | null;
  /** Optional 95% confidence interval [lo, hi] in 0..1, only when the backend provides it. */
  ci?: number[] | null;
  /** Lower is better (e.g. sandbox failure rate): colours the bar differently. */
  invert?: boolean;
  hint?: string;
}

/** Horizontal rate bars with optional confidence-interval whiskers. */
export function RateBars({ items }: { items: RateItem[] }) {
  return (
    <ul className="space-y-4">
      {items.map((it) => {
        const v = it.value;
        const ci = it.ci && it.ci.length === 2 ? it.ci : null;
        const color = it.invert ? "bg-warn" : "bg-accent";
        return (
          <li key={it.label}>
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
              <span className="text-muted">{it.label}</span>
              <span className="font-medium tabular-nums">{pct(v)}{ci && <span className="ml-2 text-xs font-normal text-subtle">95% CI {ciText(ci)}</span>}</span>
            </div>
            <div className="relative h-2.5 rounded-full bg-raised ring-1 ring-inset ring-line" role="meter" aria-label={it.label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={v === null ? undefined : Math.round(v * 100)} aria-valuetext={pct(v)}>
              {v !== null && <div className={`h-full rounded-full ${color} transition-[width] duration-700 ease-out`} style={{ width: `${Math.min(100, Math.max(0, v * 100))}%` }} />}
              {ci && <div className="absolute top-1/2 h-4 -translate-y-1/2 rounded-sm border-x-2 border-fg/70" style={{ left: `${ci[0] * 100}%`, width: `${Math.max(0.5, (ci[1] - ci[0]) * 100)}%` }}><div className="absolute left-0 right-0 top-1/2 h-px bg-fg/50" /></div>}
            </div>
            {it.hint && <p className="mt-1 text-2xs text-subtle">{it.hint}</p>}
          </li>
        );
      })}
    </ul>
  );
}

/** Compact similarity/relevance meter used by RAG results. */
export function ScoreBar({ score }: { score: number }) {
  const v = Math.max(0, Math.min(1, score));
  return (
    <div className="flex items-center gap-2" title={`Similarity ${score.toFixed(3)}`}>
      <div className="h-1.5 w-20 overflow-hidden rounded-full bg-raised ring-1 ring-inset ring-line" role="meter" aria-label="Relevance" aria-valuemin={0} aria-valuemax={1} aria-valuenow={Number(v.toFixed(3))}>
        <div className="h-full rounded-full bg-gradient-to-r from-accent/60 to-accent transition-[width] duration-500" style={{ width: `${v * 100}%` }} />
      </div>
      <span className="code-font text-2xs tabular-nums text-muted">{score.toFixed(3)}</span>
    </div>
  );
}
