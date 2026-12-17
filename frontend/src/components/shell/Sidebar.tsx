import { useEffect } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { PanelLeftClose, PanelLeftOpen, X } from "lucide-react";
import { cn } from "../../lib/cn";
import { runBucket } from "../../lib/format";
import { Logo, Tooltip } from "../ui";
import { NAV } from "./nav";
import { useRuns } from "./RunsContext";

const GROUPS = ["Workspace", "Agents", "Insights", "System"] as const;

function NavList({ collapsed, onNavigate }: { collapsed: boolean; onNavigate?: () => void }) {
  const { runs } = useRuns();
  const approvals = (runs ?? []).filter((r) => runBucket(r.status) === "approval").length;
  const active = (runs ?? []).filter((r) => runBucket(r.status) === "active").length;

  return (
    <nav aria-label="Main" className="flex-1 space-y-5 px-3 py-4">
      {GROUPS.map((g) => (
        <div key={g}>
          {!collapsed && <p className="mb-1.5 px-3 text-2xs font-semibold uppercase tracking-wider text-subtle">{g}</p>}
          {collapsed && <div className="mx-3 mb-2 h-px bg-line" />}
          <ul className="space-y-0.5">
            {NAV.filter((n) => n.group === g).map((n) => {
              const badge = n.to === "/runs" ? (approvals > 0 ? { n: approvals, cls: "bg-warn/15 text-warn" } : active > 0 ? { n: active, cls: "bg-info/15 text-info" } : null) : null;
              const link = (
                <NavLink to={n.to} end={n.to === "/"} onClick={onNavigate} aria-label={collapsed ? n.label : undefined}
                  className={({ isActive }) => cn("group relative flex h-9 items-center gap-3 rounded-md px-3 text-sm font-medium transition-colors duration-150", collapsed && "justify-center px-0", isActive ? "bg-accent/10 text-fg" : "text-muted hover:bg-raised hover:text-fg")}>
                  {({ isActive }) => (
                    <>
                      <span className={cn("absolute -left-3 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-accent transition-all duration-200", isActive ? "opacity-100" : "scale-y-0 opacity-0")} aria-hidden />
                      <n.icon className={cn("h-[18px] w-[18px] shrink-0 transition-colors", isActive ? "text-accent" : "text-subtle group-hover:text-fg")} aria-hidden />
                      {!collapsed && <span className="flex-1 truncate">{n.label}</span>}
                      {badge && !collapsed && <span className={cn("rounded-full px-1.5 text-2xs font-semibold tabular-nums", badge.cls)} aria-label={`${badge.n} runs`}>{badge.n}</span>}
                      {badge && collapsed && <span className={cn("absolute right-1.5 top-1.5 h-2 w-2 rounded-full", approvals > 0 ? "bg-warn" : "bg-info")} aria-hidden />}
                    </>
                  )}
                </NavLink>
              );
              return <li key={n.to}>{collapsed ? <Tooltip content={n.label} side="right"><span className="block w-full [&>a]:w-full">{link}</span></Tooltip> : link}</li>;
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

export function Sidebar({ collapsed, onToggle, mobileOpen, onMobileClose }: { collapsed: boolean; onToggle: () => void; mobileOpen: boolean; onMobileClose: () => void }) {
  const { pathname } = useLocation();
  useEffect(() => { onMobileClose(); }, [pathname, onMobileClose]);
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onMobileClose(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [mobileOpen, onMobileClose]);

  return (
    <>
      {/* Desktop: sticky, collapsible */}
      <aside className={cn("sticky top-0 hidden h-screen shrink-0 flex-col border-r border-line bg-surface transition-[width] duration-300 ease-out lg:flex", collapsed ? "w-[4.5rem]" : "w-64")}>
        <div className={cn("flex h-14 items-center border-b border-line", collapsed ? "justify-center" : "px-5")}><Logo collapsed={collapsed} /></div>
        <div className="flex-1 overflow-y-auto overflow-x-hidden"><NavList collapsed={collapsed} /></div>
        <div className="border-t border-line p-3">
          <Tooltip content={collapsed ? "Expand sidebar" : "Collapse sidebar"} side="right">
            <button type="button" onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed}
              className={cn("flex h-9 w-full items-center gap-3 rounded-md text-sm text-muted transition-colors hover:bg-raised hover:text-fg", collapsed ? "justify-center" : "px-3")}>
              {collapsed ? <PanelLeftOpen className="h-[18px] w-[18px]" /> : <><PanelLeftClose className="h-[18px] w-[18px]" /><span>Collapse</span></>}
            </button>
          </Tooltip>
        </div>
      </aside>

      {/* Mobile: slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-[80] lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-black/60" onClick={onMobileClose} aria-hidden />
          <aside role="dialog" aria-modal="true" aria-label="Navigation" className="absolute inset-y-0 left-0 flex w-72 max-w-[85vw] animate-slide-in flex-col border-r border-line-strong bg-surface shadow-pop">
            <div className="flex h-14 items-center justify-between border-b border-line px-5">
              <Logo />
              <button type="button" onClick={onMobileClose} aria-label="Close navigation" className="rounded-md p-1.5 text-muted hover:bg-raised hover:text-fg"><X className="h-4 w-4" /></button>
            </div>
            <div className="flex-1 overflow-y-auto"><NavList collapsed={false} onNavigate={onMobileClose} /></div>
          </aside>
        </div>
      )}
    </>
  );
}
