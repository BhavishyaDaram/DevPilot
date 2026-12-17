import { useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

type Side = "top" | "bottom" | "right";

/** Hover/focus tooltip rendered in a portal, so it is never clipped by scroll containers or the collapsed sidebar. */
export function Tooltip({ content, children, side = "top", disabled = false }: { content: ReactNode; children: ReactNode; side?: Side; disabled?: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [pos, setPos] = useState<{ x: number; y: number } | null>(null);
  const id = useId();

  const show = () => {
    if (disabled || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    setPos(side === "right" ? { x: r.right + 10, y: r.top + r.height / 2 } : side === "bottom" ? { x: r.left + r.width / 2, y: r.bottom + 8 } : { x: r.left + r.width / 2, y: r.top - 8 });
  };
  const hide = () => setPos(null);
  const transform = side === "right" ? "translateY(-50%)" : side === "bottom" ? "translateX(-50%)" : "translate(-50%,-100%)";

  return (
    <span ref={ref} className="inline-flex" onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide} onKeyDown={(e) => { if (e.key === "Escape") hide(); }} aria-describedby={pos ? id : undefined}>
      {children}
      {pos && !disabled && createPortal(
        <div id={id} role="tooltip" style={{ position: "fixed", left: pos.x, top: pos.y, transform }} className="pointer-events-none z-[100] max-w-xs animate-fade-in rounded-md bg-overlay px-2 py-1 text-xs font-medium text-fg shadow-pop">{content}</div>,
        document.body,
      )}
    </span>
  );
}
