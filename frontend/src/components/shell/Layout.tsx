import { Suspense, useCallback, useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { Skeleton } from "../ui";
import { CommandPalette } from "./CommandPalette";
import { RunsProvider } from "./RunsContext";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

const KEY = "devpilot.sidebar";

function PageSkeleton() {
  return (
    <div className="space-y-6" aria-busy="true" aria-label="Loading page">
      <div className="space-y-2"><Skeleton className="h-7 w-56" /><Skeleton className="h-4 w-80 max-w-full" /></div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      <Skeleton className="h-64" />
    </div>
  );
}

export default function Layout() {
  const { pathname } = useLocation();
  const [collapsed, setCollapsed] = useState<boolean>(() => { try { return localStorage.getItem(KEY) === "1"; } catch { return false; } });
  const [mobile, setMobile] = useState(false);
  const [palette, setPalette] = useState(false);
  const closeMobile = useCallback(() => setMobile(false), []);
  const closePalette = useCallback(() => setPalette(false), []);

  const toggle = useCallback(() => setCollapsed((c) => { try { localStorage.setItem(KEY, c ? "0" : "1"); } catch { /* ignore */ } return !c; }), []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((p) => !p); }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  // Keep the key stable across run sub-tabs (/runs/:id/*) so the live SSE stream is not torn down on tab switches.
  const pageKey = pathname.split("/").slice(0, 3).join("/");

  return (
    <RunsProvider>
      <a href="#main" className="sr-only z-[200] rounded-md bg-accent px-3 py-2 text-sm font-medium text-accent-fg focus:not-sr-only focus:fixed focus:left-4 focus:top-4">Skip to content</a>
      <div className="flex min-h-screen bg-canvas">
        <Sidebar collapsed={collapsed} onToggle={toggle} mobileOpen={mobile} onMobileClose={closeMobile} />
        <div className="flex min-w-0 flex-1 flex-col">
          <Topbar onOpenMenu={() => setMobile(true)} onOpenPalette={() => setPalette(true)} />
          <main id="main" tabIndex={-1} className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 focus:outline-none sm:px-6 lg:px-8">
            <div key={pageKey} className="animate-fade-up">
              <Suspense fallback={<PageSkeleton />}><Outlet /></Suspense>
            </div>
          </main>
        </div>
      </div>
      <CommandPalette open={palette} onClose={closePalette} />
    </RunsProvider>
  );
}
