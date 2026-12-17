import { memo, useMemo, useState } from "react";
import { ChevronDown, FileMinus2, FilePlus2, FileText, Search } from "lucide-react";
import { cn } from "../lib/cn";
import { parseUnifiedDiff, type FileDiff } from "../lib/diff";
import { highlightLine, langFromPath, normalizeLang } from "../lib/highlight";
import { Button, CopyButton, Input } from "./ui";

const ROW = { add: "bg-ok/[.09]", del: "bg-bad/[.09]", ctx: "" } as const;
const GUTTER = { add: "bg-ok/[.14] text-ok/80", del: "bg-bad/[.14] text-bad/80", ctx: "text-subtle" } as const;
const SIGN = { add: "+", del: "−", ctx: " " } as const;

const StatusIcon = ({ s }: { s: FileDiff["status"] }) => s === "added" ? <FilePlus2 className="h-4 w-4 text-ok" /> : s === "deleted" ? <FileMinus2 className="h-4 w-4 text-bad" /> : <FileText className="h-4 w-4 text-info" />;

/** Five-square add/delete proportion, like GitHub. */
function ChangeBar({ a, d }: { a: number; d: number }) {
  const t = a + d || 1;
  const greens = Math.round((a / t) * 5);
  return <span className="hidden gap-px sm:flex" aria-hidden>{[0, 1, 2, 3, 4].map((i) => <i key={i} className={cn("h-2 w-2 rounded-[2px]", a + d === 0 ? "bg-line-strong" : i < greens ? "bg-ok" : "bg-bad")} />)}</span>;
}

const FileBlock = memo(function FileBlock({ file, index, collapsed, onToggle, hunkCollapsed, onToggleHunk }: {
  file: FileDiff; index: number; collapsed: boolean; onToggle: () => void; hunkCollapsed: Set<string>; onToggleHunk: (k: string) => void;
}) {
  const lang = normalizeLang(langFromPath(file.path));
  const total = file.hunks.reduce((n, h) => n + h.lines.length, 0);
  const rendered = useMemo(() => file.hunks.map((h) => h.lines.map((l) => (total > 2500 ? [{ t: l.text }] : highlightLine(l.text, lang)))), [file, lang, total]);
  const slash = file.path.lastIndexOf("/");
  return (
    <div id={`diff-file-${index}`} className="scroll-mt-20 rounded-xl border border-line bg-surface">
      <div className={cn("sticky top-14 z-10 flex items-center gap-3 border-line bg-surface/95 px-3 py-2 backdrop-blur", collapsed ? "rounded-xl" : "rounded-t-xl border-b")}>
        <button type="button" onClick={onToggle} aria-expanded={!collapsed} aria-label={`${collapsed ? "Expand" : "Collapse"} ${file.path}`} className="rounded p-1 text-muted hover:bg-raised hover:text-fg"><ChevronDown className={cn("h-4 w-4 transition-transform duration-200", collapsed && "-rotate-90")} /></button>
        <StatusIcon s={file.status} />
        <span className="code-font min-w-0 flex-1 truncate text-xs" title={file.path}><span className="text-subtle">{slash >= 0 ? file.path.slice(0, slash + 1) : ""}</span><span className="font-medium">{slash >= 0 ? file.path.slice(slash + 1) : file.path}</span></span>
        <span className="code-font text-xs font-medium text-ok">+{file.additions}</span><span className="code-font text-xs font-medium text-bad">−{file.deletions}</span>
        <ChangeBar a={file.additions} d={file.deletions} />
        <CopyButton text={file.path} label="Copy file path" />
      </div>
      {!collapsed && (
        <div className="overflow-x-auto rounded-b-xl">
          <table className="code-font w-full border-collapse text-xs leading-5">
            <tbody>
              {file.hunks.length === 0 && <tr><td className="px-4 py-3 text-muted">No textual changes (binary or mode change).</td></tr>}
              {file.hunks.map((h, hi) => {
                const key = `${file.path}#${hi}`;
                const closed = hunkCollapsed.has(key);
                return [
                  <tr key={`h${hi}`} className="cursor-pointer bg-info/[.08] text-info transition-colors hover:bg-info/[.14]" onClick={() => onToggleHunk(key)}>
                    <td colSpan={4} className="px-3 py-1"><button type="button" aria-expanded={!closed} className="flex w-full items-center gap-2 text-left"><ChevronDown className={cn("h-3 w-3 shrink-0 transition-transform", closed && "-rotate-90")} /><span className="truncate">{h.header}</span>{closed && <span className="ml-auto shrink-0 text-subtle">{h.lines.length} lines hidden</span>}</button></td>
                  </tr>,
                  ...(closed ? [] : h.lines.map((l, li) => (
                    <tr key={`${hi}-${li}`} className={ROW[l.kind]}>
                      <td className={cn("w-12 select-none px-2 text-right", GUTTER[l.kind])}>{l.oldNo ?? ""}</td>
                      <td className={cn("w-12 select-none px-2 text-right", GUTTER[l.kind])}>{l.newNo ?? ""}</td>
                      <td className={cn("w-5 select-none text-center", l.kind === "add" ? "text-ok" : l.kind === "del" ? "text-bad" : "text-subtle")}>{SIGN[l.kind]}</td>
                      <td className="whitespace-pre pr-4">{rendered[hi][li].map((t, k) => (t.c ? <span key={k} className={t.c}>{t.t}</span> : t.t))}</td>
                    </tr>
                  ))),
                ];
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
});

/** Code-review style diff: file navigation, per-file and per-hunk collapsing, line numbers, syntax highlighting. */
export default function DiffView({ diff }: { diff: string }) {
  const files = useMemo(() => parseUnifiedDiff(diff), [diff]);
  const [filter, setFilter] = useState("");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());
  const [hunks, setHunks] = useState<Set<string>>(new Set());

  const toggle = (set: Set<string>, k: string) => { const n = new Set(set); if (n.has(k)) n.delete(k); else n.add(k); return n; };
  const visible = files.map((f, i) => ({ f, i })).filter(({ f }) => f.path.toLowerCase().includes(filter.toLowerCase()));

  function jump(i: number) {
    const el = document.getElementById(`diff-file-${i}`);
    if (!el) return;
    setCollapsed((c) => { const n = new Set(c); n.delete(files[i].path); return n; });
    const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" });
  }

  if (files.length === 0) return <p className="text-sm text-muted">No changes.</p>;
  return (
    <div className="grid gap-5 lg:grid-cols-[16rem_minmax(0,1fr)]">
      <aside className="lg:sticky lg:top-20 lg:self-start" aria-label="Changed files">
        <div className="rounded-xl border border-line bg-surface p-2">
          <Input icon={<Search className="h-3.5 w-3.5" />} value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter files" aria-label="Filter changed files" className="h-8 text-xs" />
          <ul className="mt-2 max-h-52 space-y-0.5 overflow-y-auto lg:max-h-[calc(100vh-14rem)]">
            {visible.map(({ f, i }) => (
              <li key={f.path}>
                <button type="button" onClick={() => jump(i)} className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-xs transition-colors hover:bg-raised" title={f.path}>
                  <StatusIcon s={f.status} />
                  <span className="code-font min-w-0 flex-1 truncate">{f.path.split("/").pop()}</span>
                  <span className="code-font shrink-0 text-2xs"><span className="text-ok">+{f.additions}</span> <span className="text-bad">−{f.deletions}</span></span>
                </button>
              </li>
            ))}
            {visible.length === 0 && <li className="px-2 py-3 text-xs text-muted">No matching files.</li>}
          </ul>
        </div>
      </aside>
      <div className="min-w-0 space-y-4">
        <div className="flex justify-end gap-2">
          <Button size="sm" variant="secondary" onClick={() => { setCollapsed(new Set()); setHunks(new Set()); }}>Expand all</Button>
          <Button size="sm" variant="secondary" onClick={() => setCollapsed(new Set(files.map((f) => f.path)))}>Collapse all</Button>
        </div>
        {files.map((f, i) => <FileBlock key={f.path} file={f} index={i} collapsed={collapsed.has(f.path)} onToggle={() => setCollapsed((c) => toggle(c, f.path))} hunkCollapsed={hunks} onToggleHunk={(k) => setHunks((h) => toggle(h, k))} />)}
      </div>
    </div>
  );
}
