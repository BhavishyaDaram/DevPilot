import { useId } from "react";
import { cn } from "../../lib/cn";

/** DevPilot mark: a pilot's chevron inside a gradient tile. */
export function LogoMark({ className }: { className?: string }) {
  const g = useId();
  return (
    <svg viewBox="0 0 32 32" className={cn("h-8 w-8", className)} role="img" aria-label="DevPilot">
      <defs>
        <linearGradient id={g} x1="0" y1="0" x2="1" y2="1"><stop offset="0" stopColor="#9a9bff" /><stop offset="1" stopColor="#5b4bff" /></linearGradient>
      </defs>
      <rect width="32" height="32" rx="8.5" fill={`url(#${g})`} />
      <rect x=".5" y=".5" width="31" height="31" rx="8" fill="none" stroke="#fff" strokeOpacity=".22" />
      <path d="M9 21.5 16 8l7 13.5-7-3.4z" fill="#fff" />
      <circle cx="16" cy="24.2" r="1.2" fill="#fff" fillOpacity=".7" />
    </svg>
  );
}

export function Logo({ collapsed, className }: { collapsed?: boolean; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      {!collapsed && <span className="text-[15px] font-semibold tracking-tight">Dev<span className="text-gradient">Pilot</span></span>}
    </div>
  );
}
