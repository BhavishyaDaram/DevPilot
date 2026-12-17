import { useCallback, useEffect, useRef, useState } from "react";
import { api, apiError, streamRunEvents } from "./api";
import { parseSse } from "./lib/events";
import type { RunEvent, RunView } from "./types";

export interface Async<T> { data: T | null; error: string | null; loading: boolean; reload: () => void }

/** Run an async loader and expose loading / error / data states. */
export function useAsync<T>(fn: () => Promise<T>, deps: unknown[] = []): Async<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setLoading(true);
    fn().then((d) => { if (live) { setData(d); setError(null); } })
      .catch((e) => { if (live) setError(apiError(e)); })
      .finally(() => { if (live) setLoading(false); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: useCallback(() => setTick((t) => t + 1), []) };
}

export interface LiveRun { run: RunView | null; events: RunEvent[]; error: string | null; loading: boolean; live: boolean; refresh: () => void }

/** Loads a run and keeps it live: SSE for events, re-fetching the run whenever new events arrive; polling as a fallback. */
export function useLiveRun(runId: string): LiveRun {
  const [run, setRun] = useState<RunView | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(false);
  const lastId = useRef(0);

  const refresh = useCallback(() => {
    api.run(runId).then((r) => { setRun(r); setError(null); }).catch((e) => setError(apiError(e))).finally(() => setLoading(false));
  }, [runId]);

  useEffect(() => {
    lastId.current = 0;
    setEvents([]);
    refresh();
    api.events(runId, 0).then((ev) => { setEvents(ev); lastId.current = ev.length ? ev[ev.length - 1].id : 0; }).catch(() => undefined);
    const ctl = new AbortController();
    let poll: ReturnType<typeof setInterval> | undefined;
    const onEvents = (ev: RunEvent[]) => {
      setEvents((prev) => { const seen = new Set(prev.map((e) => e.id)); return [...prev, ...ev.filter((e) => !seen.has(e.id))]; });
      lastId.current = ev[ev.length - 1].id;
      refresh();
    };
    setLive(true);
    streamRunEvents(runId, lastId.current, onEvents, ctl.signal, parseSse)
      .then(() => { setLive(false); refresh(); })
      .catch((e) => {
        if (ctl.signal.aborted) return;
        setLive(false);   // fall back to polling when streaming is unavailable
        poll = setInterval(() => {
          api.events(runId, lastId.current).then((ev) => { if (ev.length) onEvents(ev); }).catch(() => undefined);
          refresh();
        }, 2000);
        void e;
      });
    return () => { ctl.abort(); if (poll) clearInterval(poll); };
  }, [runId, refresh]);

  return { run, events, error, loading, live, refresh };
}

/** Re-renders on an interval so relative times and live elapsed durations stay fresh. Pauses while the tab is hidden. */
export function useNow(intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => { if (document.visibilityState === "visible") setNow(Date.now()); }, intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

let maxRetriesPromise: Promise<number | null> | null = null;
/** The configured retry limit (from /settings), fetched once. Null while loading or unavailable. */
export function useMaxRetries(): number | null {
  const [v, setV] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    maxRetriesPromise ??= api.settings().then((s) => s.max_retries ?? null).catch(() => { maxRetriesPromise = null; return null; });
    void maxRetriesPromise.then((n) => { if (live) setV(n); });
    return () => { live = false; };
  }, []);
  return v;
}
