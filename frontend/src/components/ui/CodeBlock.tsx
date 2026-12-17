import { useEffect, useRef, useState } from "react";
import { Check, Copy } from "lucide-react";
import { cn } from "../../lib/cn";
import { highlightLine, normalizeLang } from "../../lib/highlight";
import { IconButton } from "./Button";
import { useToast } from "./Toast";

export async function copyText(text: string): Promise<boolean> {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* fall through to the legacy path */ }
  try {
    const ta = document.createElement("textarea");
    ta.value = text; ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.appendChild(ta); ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch { return false; }
}

export function CopyButton({ text, label = "Copy", className }: { text: string; label?: string; className?: string }) {
  const toast = useToast();
  const [done, setDone] = useState(false);
  const timer = useRef<number>();
  useEffect(() => () => window.clearTimeout(timer.current), []);
  async function go() {
    if (await copyText(text)) { setDone(true); toast.success("Copied to clipboard"); window.clearTimeout(timer.current); timer.current = window.setTimeout(() => setDone(false), 1500); }
    else toast.error("Could not copy", "Your browser blocked clipboard access.");
  }
  return <IconButton label={done ? "Copied" : label} className={cn("h-7 w-7", className)} onClick={() => void go()}>{done ? <Check className="h-3.5 w-3.5 text-ok" /> : <Copy className="h-3.5 w-3.5" />}</IconButton>;
}

/** Syntax-highlighted, copyable code/log viewer. Pass `lang="text"` for logs. */
export function CodeBlock({ code, lang = "text", title, maxHeight = "20rem", lineNumbers = false, startLine = 1, className }: {
  code: string; lang?: string; title?: string; maxHeight?: string; lineNumbers?: boolean; startLine?: number; className?: string;
}) {
  const l = normalizeLang(lang);
  const lines = code.replace(/\n$/, "").split("\n");
  const highlight = lines.length <= 1500;
  return (
    <div className={cn("overflow-hidden rounded-lg border border-line bg-[rgb(var(--code-bg))]", className)}>
      <div className="flex items-center justify-between border-b border-line px-3 py-1.5">
        <span className="truncate text-2xs font-medium text-subtle">{title ?? (lang === "text" ? "output" : lang)}</span>
        <CopyButton text={code} label="Copy code" />
      </div>
      <pre className="code-font overflow-auto py-2 text-xs leading-5" style={{ maxHeight }} tabIndex={0}>
        {lines.map((ln, i) => (
          <div key={i} className="flex px-3 hover:bg-raised/50">
            {lineNumbers && <span className="mr-4 w-8 shrink-0 select-none text-right text-subtle">{startLine + i}</span>}
            <code className="whitespace-pre">{(highlight ? highlightLine(ln, l) : [{ t: ln }]).map((t, j) => (t.c ? <span key={j} className={t.c}>{t.t}</span> : t.t))}{ln === "" ? " " : ""}</code>
          </div>
        ))}
      </pre>
    </div>
  );
}
