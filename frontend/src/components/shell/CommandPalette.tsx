import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import { CornerDownLeft, FolderGit2, LogOut, Moon, PlayCircle, Plus, Search, Sparkles, Sun } from "lucide-react";
import { api } from "../../api";
import { useAuth } from "../../auth";
import { cn } from "../../lib/cn";
import { label as statusLabel } from "../../lib/format";
import { useTheme } from "../../theme";
import type { Repo } from "../../types";
import { NAV } from "./nav";
import { useRuns } from "./RunsContext";

interface Cmd { id: string; group: string; label: string; sub?: string; icon: ReactNode; keywords?: string; run: () => void }

const score = (c: Cmd, q: string): boolean => {
  const hay = `${c.label} ${c.sub ?? ""} ${c.keywords ?? ""}`.toLowerCase();
  return q.toLowerCase().split(/\s+/).filter(Boolean).every((t) => hay.includes(t));
};

/** Global command palette (Ctrl/Cmd + K): navigate, act, jump to a run, or search code. */
export function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const nav = useNavigate();
  const { logout } = useAuth();
  const { resolved, setPref } = useTheme();
  const { runs } = useRuns();
  const [q, setQ] = useState("");
  const [active, setActive] = useState(0);
  const [repos, setRepos] = useState<Repo[]>([]);
  const list = useRef<HTMLUListElement>(null);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setQ(""); setActive(0);
    const prev = document.activeElement as HTMLElement | null;
    input.current?.focus();
    let live = true;
    api.repos().then((r) => { if (live) setRepos(r); }).catch(() => undefined);
    return () => { live = false; prev?.focus?.(); };
  }, [open]);

  const go = (fn: () => void) => () => { onClose(); fn(); };

  const commands = useMemo<Cmd[]>(() => {
    const out: Cmd[] = NAV.map((n) => ({ id: `nav:${n.to}`, group: "Navigate", label: n.label, keywords: n.keywords, icon: <n.icon className="h-4 w-4" />, run: go(() => nav(n.to)) }));
    out.push(
      { id: "act:new", group: "Actions", label: "Create a new task", sub: "Start DevPilot on a GitHub issue", icon: <Sparkles className="h-4 w-4" />, run: go(() => nav("/new")) },
      { id: "act:connect", group: "Actions", label: "Connect a repository", icon: <Plus className="h-4 w-4" />, run: go(() => nav("/repositories?connect=1")) },
      { id: "act:theme", group: "Actions", label: resolved === "dark" ? "Switch to light theme" : "Switch to dark theme", keywords: "appearance mode", icon: resolved === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />, run: go(() => setPref(resolved === "dark" ? "light" : "dark")) },
      { id: "act:out", group: "Actions", label: "Sign out", icon: <LogOut className="h-4 w-4" />, run: go(logout) },
    );
    for (const r of repos) out.push({ id: `repo:${r.id}`, group: "Repositories", label: `Search code in ${r.owner}/${r.name}`, keywords: "repository rag", icon: <FolderGit2 className="h-4 w-4" />, run: go(() => nav(`/search?repo=${r.id}`)) });
    for (const r of (runs ?? []).slice(0, 40)) out.push({ id: `run:${r.id}`, group: "Runs", label: `#${r.issue_number} ${r.title || "(untitled)"}`, sub: `${r.owner}/${r.repo} · ${statusLabel(r.status)} · ${r.id}`, keywords: `${r.id} run`, icon: <PlayCircle className="h-4 w-4" />, run: go(() => nav(`/runs/${r.id}`)) });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [repos, runs, resolved, nav]);

  const results = useMemo(() => {
    const t = q.trim();
    const base = t ? commands.filter((c) => score(c, t)) : commands.filter((c) => c.group !== "Runs" && c.group !== "Repositories");
    const extra: Cmd[] = t ? [{ id: "act:search", group: "Search", label: `Search code for “${t}”`, sub: "Semantic search over an indexed repository", icon: <Search className="h-4 w-4" />, run: go(() => nav(`/search?q=${encodeURIComponent(t)}`)) }] : [];
    return [...extra, ...base].slice(0, 30);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, commands, nav]);

  useEffect(() => { setActive(0); }, [q]);
  useEffect(() => { list.current?.querySelector<HTMLElement>(`[data-i="${active}"]`)?.scrollIntoView({ block: "nearest" }); }, [active]);

  if (!open) return null;

  function onKey(e: React.KeyboardEvent) {
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(results.length - 1, a + 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(0, a - 1)); }
    else if (e.key === "Enter") { e.preventDefault(); results[active]?.run(); }
    else if (e.key === "Escape") { e.preventDefault(); onClose(); }
  }

  let lastGroup = "";
  return createPortal(
    <div className="fixed inset-0 z-[95] flex items-start justify-center px-4 pt-[12vh]" onKeyDown={onKey}>
      <div className="absolute inset-0 animate-fade-in bg-black/60 backdrop-blur-[2px]" onClick={onClose} aria-hidden />
      <div role="dialog" aria-modal="true" aria-label="Command palette" className="relative z-10 w-full max-w-xl animate-pop-in overflow-hidden rounded-xl border border-line-strong bg-overlay shadow-pop">
        <div className="flex items-center gap-3 border-b border-line px-4">
          <Search className="h-4 w-4 text-subtle" aria-hidden />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} role="combobox" aria-expanded="true" aria-controls="cmd-list" aria-activedescendant={results[active] ? `cmd-${results[active].id}` : undefined} aria-label="Search commands"
            placeholder="Search pages, runs, repositories, or code..." className="h-12 flex-1 bg-transparent text-sm text-fg placeholder:text-subtle focus:outline-none" />
          <kbd className="rounded bg-raised px-1.5 py-0.5 text-2xs text-muted ring-1 ring-inset ring-line">Esc</kbd>
        </div>
        <ul ref={list} id="cmd-list" role="listbox" className="max-h-[50vh] overflow-y-auto p-2">
          {results.length === 0 && <li className="px-3 py-10 text-center text-sm text-muted">No results for “{q}”.</li>}
          {results.map((c, i) => {
            const header = c.group !== lastGroup ? <li role="presentation" className="px-3 pb-1 pt-2 text-2xs font-semibold uppercase tracking-wider text-subtle">{c.group}</li> : null;
            lastGroup = c.group;
            return (
              <li key={c.id} role="presentation">
                {header}
                <div id={`cmd-${c.id}`} data-i={i} role="option" aria-selected={i === active} onMouseMove={() => setActive(i)} onClick={c.run}
                  className={cn("flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2 text-sm", i === active ? "bg-accent/10 text-fg" : "text-muted")}>
                  <span className={i === active ? "text-accent" : "text-subtle"}>{c.icon}</span>
                  <span className="min-w-0 flex-1"><span className="block truncate text-fg">{c.label}</span>{c.sub && <span className="block truncate text-xs text-subtle">{c.sub}</span>}</span>
                  {i === active && <CornerDownLeft className="h-3.5 w-3.5 text-subtle" aria-hidden />}
                </div>
              </li>
            );
          })}
        </ul>
        <div className="flex items-center gap-4 border-t border-line px-4 py-2 text-2xs text-subtle"><span>↑↓ navigate</span><span>↵ select</span><span>esc close</span></div>
      </div>
    </div>,
    document.body,
  );
}
