import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { cn } from "../../lib/cn";

/** Click-to-open menu with outside-click, Esc and arrow-key navigation. */
export function Dropdown({ button, ariaLabel, buttonClassName, children, align = "end", panelClassName }: {
  button: ReactNode; ariaLabel: string; buttonClassName?: string; children: (close: () => void) => ReactNode; align?: "start" | "end"; panelClassName?: string;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const close = useCallback(() => setOpen(false), []);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => { if (root.current && !root.current.contains(e.target as Node)) setOpen(false); };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") { setOpen(false); trigger.current?.focus(); }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        const items = Array.from(root.current?.querySelectorAll<HTMLElement>('[role="menuitem"]:not([disabled])') ?? []);
        if (items.length === 0) return;
        e.preventDefault();
        const i = items.indexOf(document.activeElement as HTMLElement);
        items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [open]);

  return (
    <div ref={root} className="relative">
      <button ref={trigger} type="button" aria-label={ariaLabel} aria-haspopup="menu" aria-expanded={open} onClick={() => setOpen((o) => !o)} className={buttonClassName}>{button}</button>
      {open && (
        <div role="menu" className={cn("absolute z-50 mt-2 min-w-[12rem] origin-top animate-pop-in rounded-lg border border-line-strong bg-overlay p-1 shadow-pop", align === "end" ? "right-0" : "left-0", panelClassName)}>
          {children(close)}
        </div>
      )}
    </div>
  );
}

export function MenuItem({ icon, children, onClick, active, danger, hint }: { icon?: ReactNode; children: ReactNode; onClick: () => void; active?: boolean; danger?: boolean; hint?: ReactNode }) {
  return (
    <button type="button" role="menuitem" onClick={onClick}
      className={cn("flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm transition-colors hover:bg-raised focus:bg-raised focus:outline-none", danger ? "text-bad" : "text-fg", active && "bg-raised")}>
      {icon && <span className="text-muted">{icon}</span>}
      <span className="flex-1">{children}</span>
      {hint && <span className="text-xs text-subtle">{hint}</span>}
    </button>
  );
}

export const MenuLabel = ({ children }: { children: ReactNode }) => <p className="px-2.5 pb-1 pt-2 text-2xs font-semibold uppercase tracking-wider text-subtle">{children}</p>;
export const MenuDivider = () => <div className="my-1 h-px bg-line" role="separator" />;
