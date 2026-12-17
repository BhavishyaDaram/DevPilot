import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from "react";
import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { cn } from "../../lib/cn";

type ToastTone = "success" | "error" | "info";
interface ToastItem { id: number; tone: ToastTone; title: string; description?: string }
interface ToastApi { success: (title: string, description?: string) => void; error: (title: string, description?: string) => void; info: (title: string, description?: string) => void }

const Ctx = createContext<ToastApi | null>(null);
const ICON = { success: CheckCircle2, error: AlertCircle, info: Info };
const COLOR = { success: "text-ok", error: "text-bad", info: "text-info" };

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const seq = useRef(0);
  const dismiss = useCallback((id: number) => setItems((l) => l.filter((t) => t.id !== id)), []);
  const push = useCallback((tone: ToastTone, title: string, description?: string) => {
    const id = ++seq.current;
    setItems((l) => [...l.slice(-3), { id, tone, title, description }]);
    window.setTimeout(() => dismiss(id), tone === "error" ? 7000 : 4000);
  }, [dismiss]);
  const api = useMemo<ToastApi>(() => ({ success: (t, d) => push("success", t, d), error: (t, d) => push("error", t, d), info: (t, d) => push("info", t, d) }), [push]);

  return (
    <Ctx.Provider value={api}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-0 z-[110] flex flex-col items-center gap-2 p-4 sm:items-end">
        {items.map((t) => {
          const Icon = ICON[t.tone];
          return (
            <div key={t.id} role={t.tone === "error" ? "alert" : "status"} className="pointer-events-auto flex w-full max-w-sm animate-fade-up items-start gap-3 rounded-lg border border-line-strong bg-overlay p-3 shadow-pop">
              <Icon className={cn("mt-0.5 h-4 w-4 shrink-0", COLOR[t.tone])} aria-hidden />
              <div className="min-w-0 flex-1"><p className="text-sm font-medium">{t.title}</p>{t.description && <p className="mt-0.5 break-words text-xs text-muted">{t.description}</p>}</div>
              <button type="button" aria-label="Dismiss notification" onClick={() => dismiss(t.id)} className="rounded p-0.5 text-subtle hover:text-fg"><X className="h-3.5 w-3.5" /></button>
            </div>
          );
        })}
      </div>
    </Ctx.Provider>
  );
}

export function useToast(): ToastApi {
  const c = useContext(Ctx);
  if (!c) throw new Error("useToast must be used inside ToastProvider");
  return c;
}
