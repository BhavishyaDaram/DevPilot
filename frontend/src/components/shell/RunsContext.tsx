import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, apiError, isNetworkError, isUnauthorized } from "../../api";
import { useAuth } from "../../auth";
import type { RunSummary } from "../../types";

export type Connection = "connecting" | "online" | "offline";
interface RunsCtx { runs: RunSummary[] | null; error: string | null; loading: boolean; connection: Connection; reload: () => void }
const Ctx = createContext<RunsCtx | null>(null);

const POLL_MS = 8000;

/**
 * One shared, polled copy of the run list. It feeds the dashboard, runs table, sidebar badges,
 * notifications and command palette, and doubles as the backend connectivity probe.
 */
export function RunsProvider({ children }: { children: ReactNode }) {
  const { logout } = useAuth();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [connection, setConnection] = useState<Connection>("connecting");
  const alive = useRef(true);

  const load = useCallback(() => {
    api.runs()
      .then((r) => { if (!alive.current) return; setRuns(r); setError(null); setConnection("online"); })
      .catch((e) => {
        if (!alive.current) return;
        if (isUnauthorized(e)) { logout(); return; }
        setError(apiError(e));
        setConnection(isNetworkError(e) ? "offline" : "online");
      })
      .finally(() => { if (alive.current) setLoading(false); });
  }, [logout]);

  useEffect(() => {
    alive.current = true;
    load();
    const t = window.setInterval(() => { if (document.visibilityState === "visible") load(); }, POLL_MS);
    const onVis = () => { if (document.visibilityState === "visible") load(); };
    document.addEventListener("visibilitychange", onVis);
    return () => { alive.current = false; window.clearInterval(t); document.removeEventListener("visibilitychange", onVis); };
  }, [load]);

  const value = useMemo(() => ({ runs, error, loading, connection, reload: load }), [runs, error, loading, connection, load]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useRuns(): RunsCtx {
  const c = useContext(Ctx);
  if (!c) throw new Error("useRuns must be used inside RunsProvider");
  return c;
}
