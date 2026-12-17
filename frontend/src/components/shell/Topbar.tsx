import { Fragment } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Bell, CheckCircle2, ChevronRight, LogOut, Menu, Monitor, Moon, Search, ShieldCheck, Sun, User as UserIcon, Wifi, WifiOff } from "lucide-react";
import { useAuth } from "../../auth";
import { cn } from "../../lib/cn";
import { runBucket, since } from "../../lib/format";
import { useTheme, type ThemePref } from "../../theme";
import { Dropdown, IconButton, MenuDivider, MenuItem, MenuLabel, Tooltip } from "../ui";
import { breadcrumbs } from "./nav";
import { useRuns } from "./RunsContext";

const isMac = typeof navigator !== "undefined" && /mac|iphone|ipad/i.test(navigator.platform);
export const SHORTCUT = isMac ? "⌘K" : "Ctrl K";

function ConnectionPill() {
  const { connection, reload } = useRuns();
  const map = {
    online: { text: "Backend online", cls: "text-ok", dot: "bg-ok", Icon: Wifi },
    offline: { text: "Backend unreachable. Click to retry.", cls: "text-bad", dot: "bg-bad", Icon: WifiOff },
    connecting: { text: "Connecting to backend...", cls: "text-warn", dot: "bg-warn", Icon: Wifi },
  }[connection];
  return (
    <Tooltip content={map.text} side="bottom">
      <button type="button" onClick={reload} aria-label={map.text} className={cn("hidden h-9 items-center gap-2 rounded-md px-2.5 text-xs font-medium ring-1 ring-inset ring-line transition-colors hover:bg-raised sm:flex", map.cls)}>
        <span className="relative flex h-2 w-2"><span className={cn("absolute inline-flex h-full w-full rounded-full opacity-60", map.dot, connection === "online" && "animate-ping")} /><span className={cn("relative inline-flex h-2 w-2 rounded-full", map.dot)} /></span>
        <span className="hidden md:inline">{connection === "online" ? "Online" : connection === "offline" ? "Offline" : "Connecting"}</span>
      </button>
    </Tooltip>
  );
}

function Notifications() {
  const { runs } = useRuns();
  const nav = useNavigate();
  const waiting = (runs ?? []).filter((r) => runBucket(r.status) === "approval");
  return (
    <Dropdown ariaLabel={`Notifications${waiting.length ? `, ${waiting.length} awaiting approval` : ""}`} panelClassName="w-80"
      buttonClassName="relative inline-flex h-9 w-9 items-center justify-center rounded-md text-muted transition-colors hover:bg-raised hover:text-fg"
      button={<><Bell className="h-[18px] w-[18px]" />{waiting.length > 0 && <span className="absolute right-1.5 top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-warn px-1 text-2xs font-bold text-accent-fg">{waiting.length}</span>}</>}>
      {(close) => (
        <>
          <MenuLabel>Needs your approval</MenuLabel>
          {waiting.length === 0 ? (
            <div className="flex flex-col items-center gap-2 px-4 py-8 text-center"><CheckCircle2 className="h-6 w-6 text-ok" /><p className="text-sm font-medium">You're all caught up</p><p className="text-xs text-muted">Runs waiting for review will appear here.</p></div>
          ) : waiting.slice(0, 6).map((r) => (
            <MenuItem key={r.id} icon={<ShieldCheck className="h-4 w-4 text-warn" />} hint={since(r.created_at)} onClick={() => { close(); nav(`/runs/${r.id}`); }}>
              <span className="block truncate">#{r.issue_number} {r.title || r.repo}</span>
              <span className="block truncate text-xs text-muted">{r.owner}/{r.repo}</span>
            </MenuItem>
          ))}
        </>
      )}
    </Dropdown>
  );
}

const THEMES: { id: ThemePref; label: string; icon: typeof Sun }[] = [{ id: "dark", label: "Dark", icon: Moon }, { id: "light", label: "Light", icon: Sun }, { id: "system", label: "System", icon: Monitor }];

export function ThemeMenu() {
  const { pref, resolved, setPref } = useTheme();
  const Icon = resolved === "dark" ? Moon : Sun;
  return (
    <Dropdown ariaLabel="Change theme" buttonClassName="inline-flex h-9 w-9 items-center justify-center rounded-md text-muted transition-colors hover:bg-raised hover:text-fg" button={<Icon className="h-[18px] w-[18px]" />}>
      {(close) => (<><MenuLabel>Theme</MenuLabel>{THEMES.map((t) => <MenuItem key={t.id} active={pref === t.id} icon={<t.icon className="h-4 w-4" />} onClick={() => { setPref(t.id); close(); }} hint={pref === t.id ? "✓" : undefined}>{t.label}</MenuItem>)}</>)}
    </Dropdown>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const initial = (user?.username ?? "?").slice(0, 1).toUpperCase();
  return (
    <Dropdown ariaLabel="Account menu" panelClassName="w-60" buttonClassName="flex h-9 items-center gap-2 rounded-md pl-1 pr-1.5 transition-colors hover:bg-raised"
      button={<><span className="flex h-7 w-7 items-center justify-center rounded-full bg-gradient-to-br from-accent to-[#5b4bff] text-xs font-semibold text-white">{initial}</span><span className="hidden max-w-[8rem] truncate text-sm font-medium md:block">{user?.username}</span></>}>
      {(close) => (
        <>
          <div className="px-2.5 py-2">
            <p className="truncate text-sm font-semibold">{user?.username}</p>
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted"><UserIcon className="h-3 w-3" />Role: <span className="font-medium capitalize text-fg">{user?.role}</span></p>
          </div>
          <MenuDivider />
          <MenuItem danger icon={<LogOut className="h-4 w-4" />} onClick={() => { close(); logout(); }}>Sign out</MenuItem>
        </>
      )}
    </Dropdown>
  );
}

export function Topbar({ onOpenMenu, onOpenPalette }: { onOpenMenu: () => void; onOpenPalette: () => void }) {
  const { pathname } = useLocation();
  const crumbs = breadcrumbs(pathname);
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-line bg-canvas/80 px-4 backdrop-blur-md sm:px-6 lg:px-8">
      <IconButton label="Open navigation" className="lg:hidden" onClick={onOpenMenu} tooltip={false}><Menu className="h-5 w-5" /></IconButton>
      <nav aria-label="Breadcrumb" className="min-w-0 flex-1">
        <ol className="flex items-center gap-1.5 text-sm">
          {crumbs.map((c, i) => (
            <Fragment key={`${c.label}-${i}`}>
              {i > 0 && <ChevronRight className={cn("h-3.5 w-3.5 shrink-0 text-subtle", i < crumbs.length - 1 && "hidden sm:block")} aria-hidden />}
              <li className={cn("truncate", i === crumbs.length - 1 ? "font-medium" : "hidden text-muted sm:block")} aria-current={i === crumbs.length - 1 ? "page" : undefined}>
                {c.to ? <Link to={c.to} className="hover:text-fg">{c.label}</Link> : c.label}
              </li>
            </Fragment>
          ))}
        </ol>
      </nav>
      <button type="button" onClick={onOpenPalette} aria-label={`Search and commands (${SHORTCUT})`}
        className="hidden h-9 w-64 items-center gap-2 rounded-md bg-surface px-3 text-sm text-subtle ring-1 ring-inset ring-line transition hover:ring-line-strong md:flex lg:w-72">
        <Search className="h-4 w-4" /><span className="flex-1 text-left">Search or jump to...</span><kbd className="rounded bg-raised px-1.5 py-0.5 text-2xs font-medium text-muted ring-1 ring-inset ring-line">{SHORTCUT}</kbd>
      </button>
      <IconButton label="Search" className="md:hidden" onClick={onOpenPalette} tooltip={false}><Search className="h-[18px] w-[18px]" /></IconButton>
      <ConnectionPill />
      <Notifications />
      <ThemeMenu />
      <UserMenu />
    </header>
  );
}
