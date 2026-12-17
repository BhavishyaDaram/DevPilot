import type { KeyboardEvent, ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { cn } from "../../lib/cn";

export interface TabItem<T extends string> { id: T; label: string; count?: number; icon?: ReactNode }

/** Stateful tabs (filters / in-page views) with arrow-key navigation. */
export function Tabs<T extends string>({ items, value, onChange, label, className }: { items: TabItem<T>[]; value: T; onChange: (v: T) => void; label: string; className?: string }) {
  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    const i = items.findIndex((t) => t.id === value);
    const n = items[(i + (e.key === "ArrowRight" ? 1 : -1) + items.length) % items.length];
    onChange(n.id);
    (e.currentTarget.querySelector(`[data-tab="${n.id}"]`) as HTMLElement | null)?.focus();
  }
  return (
    <div role="tablist" aria-label={label} onKeyDown={onKey} className={cn("inline-flex max-w-full items-center gap-0.5 overflow-x-auto rounded-lg bg-raised p-0.5 ring-1 ring-inset ring-line", className)}>
      {items.map((t) => (
        <button key={t.id} type="button" role="tab" data-tab={t.id} aria-selected={value === t.id} tabIndex={value === t.id ? 0 : -1} onClick={() => onChange(t.id)}
          className={cn("flex items-center gap-1.5 whitespace-nowrap rounded-md px-3 py-1.5 text-xs font-medium transition-colors", value === t.id ? "bg-surface text-fg shadow-card ring-1 ring-inset ring-line-strong" : "text-muted hover:text-fg")}>
          {t.icon}{t.label}
          {t.count !== undefined && <span className={cn("rounded-full px-1.5 text-2xs tabular-nums", value === t.id ? "bg-accent/15 text-accent" : "bg-line text-subtle")}>{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** Route-based underline tabs (used by the run workspace). */
export function RouteTabs({ items, label }: { items: { to: string; label: string; icon?: ReactNode }[]; label: string }) {
  return (
    <nav aria-label={label} className="-mx-1 mb-5 flex gap-1 overflow-x-auto border-b border-line px-1">
      {items.map((t) => (
        <NavLink key={t.to} to={t.to} end className={({ isActive }) => cn("relative -mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm transition-colors", isActive ? "border-accent font-medium text-fg" : "border-transparent text-muted hover:text-fg")}>
          {t.icon}{t.label}
        </NavLink>
      ))}
    </nav>
  );
}
