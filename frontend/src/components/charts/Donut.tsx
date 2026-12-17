import type { ReactNode } from "react";

export interface DonutSegment { label: string; value: number; color: string }

/** Donut chart with a legend. `color` is any CSS colour, e.g. "rgb(var(--ok))". */
export function Donut({ segments, center, size = 132 }: { segments: DonutSegment[]; center?: ReactNode; size?: number }) {
  const total = segments.reduce((s, x) => s + x.value, 0);
  const r = 52, c = 2 * Math.PI * r;
  let acc = 0;
  return (
    <div className="flex flex-wrap items-center gap-6">
      <div className="relative shrink-0" style={{ width: size, height: size }}>
        <svg viewBox="0 0 132 132" className="h-full w-full -rotate-90" role="img" aria-label={segments.map((s) => `${s.label}: ${s.value}`).join(", ")}>
          <circle cx="66" cy="66" r={r} fill="none" stroke="rgb(var(--line))" strokeWidth="12" />
          {total > 0 && segments.filter((s) => s.value > 0).map((s) => {
            const len = (s.value / total) * c;
            const el = <circle key={s.label} cx="66" cy="66" r={r} fill="none" stroke={s.color} strokeWidth="12" strokeDasharray={`${Math.max(0, len - 2)} ${c - Math.max(0, len - 2)}`} strokeDashoffset={-acc} strokeLinecap="butt" className="transition-[stroke-dasharray] duration-700" />;
            acc += len;
            return el;
          })}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{center}</div>
      </div>
      <ul className="min-w-[8rem] flex-1 space-y-2 text-sm">
        {segments.map((s) => (
          <li key={s.label} className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2 text-muted"><i className="h-2 w-2 rounded-sm" style={{ background: s.color }} />{s.label}</span>
            <span className="font-medium tabular-nums">{s.value}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
