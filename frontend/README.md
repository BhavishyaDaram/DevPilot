# DevPilot Frontend

Premium, dark-first control center for **DevPilot**, the autonomous AI coding agent that turns GitHub issues into reviewed pull requests using specialised agents (Planner, Coder, Tester, Debugger, Reviewer).

**Stack:** React 18 · TypeScript (strict) · Vite · Tailwind CSS · React Router · Axios · lucide-react (icons).
Charts, syntax highlighting, toasts, dialogs, tooltips and the command palette are built in-house, so there are no other UI dependencies.

## Run it

```bash
npm install
cp .env.example .env        # optional; the dev server proxies /api to the backend
npm run dev                 # http://localhost:5173  (backend expected on http://127.0.0.1:8000)
```

| Command | What it does |
|---|---|
| `npm run dev` | Vite dev server with `/api` proxy (set `VITE_BACKEND_URL` to change the target) |
| `npm run typecheck` | `tsc --noEmit` (strict) |
| `npm test` | Vitest unit tests (run-state logic, SSE parsing, diff parser, highlighter, statistics) |
| `npm run build` | Typecheck + production build into `dist/` |

For a deployed build set `VITE_API_URL` to the backend origin (no `/api` suffix).

### No backend handy?
`dev-tools/mock-backend.mjs` is a dependency-free mock of the API contract (including the SSE stream) used to develop and test the UI:

```bash
node dev-tools/mock-backend.mjs   # serves http://127.0.0.1:8000
npm run dev                        # sign in with any username / 8+ char password except "wrongpass"
```

## What's here

```
src/
  api.ts auth.tsx hooks.ts types.ts   # unchanged contract: API client, auth, SSE + polling, types
  theme.tsx                           # dark / light / system theme
  components/
    ui/        # design system: Button, Badge, Card, Modal/ConfirmDialog, Dropdown, Tooltip, Tabs,
               #   Fields, Table, Toast, CodeBlock, EmptyState/ErrorState/Skeleton, PageHeader/StatCard
    charts/    # ActivityChart, Donut, RateBars (with CI whiskers), ScoreBar
    shell/     # Sidebar, Topbar, CommandPalette, Layout, shared polled RunsContext
    run/       # AgentStrip, WorkflowGraph, EventStream, StageCard
    DiffView.tsx
  lib/         # agents.ts (agent state derivation), highlight.ts, stats.ts, diff.ts, events.ts, format.ts
  pages/       # Dashboard, Repositories, Indexing, Search, NewTask, Runs, PullRequests, Evaluation, Settings, Login
    run/       # RunLayout + Monitor / Timeline / Diff / Tests / Review + ApprovalBar
```

Design tokens live as CSS variables in `src/index.css` (dark and light) and are exposed to Tailwind in `tailwind.config.js` (`bg-canvas`, `bg-surface`, `bg-raised`, `border-line`, `text-fg`, `text-muted`, `text-accent`, `text-ok/warn/bad/info`). Change the accent colour in one place (`--accent`).

## Principles

- **Real data only.** Nothing is fabricated. If the backend does not report a metric (tokens, duration, CI, cost) the UI shows `n/a`, never `0`. Agent states are derived strictly from recorded stages / run state (`lib/agents.ts`, unit-tested).
- **Backend contract untouched.** Same endpoints, request/response shapes, auth flow, and SSE stream with polling fallback. The only type change is an *optional* `body?` on `GitHubIssue`.
- **No secrets in the browser.** Settings only shows whether a credential is configured.
- **Accessible.** Keyboard-operable command palette, menus, tabs and dialogs (focus trap, Esc, focus restore), visible focus rings, ARIA roles/live regions, skip link, and `prefers-reduced-motion` support.

## Keyboard

`Ctrl/Cmd + K` opens the command palette: jump to pages, search runs by title / id, open a repository's code search, create a task, switch theme, sign out.

## Backend requirements

None. Everything works with the existing API. Two *optional* enhancements would light up more UI:
1. Include `body` on `GET /repositories/{id}/issues` to show the issue description in the New Task preview (the UI shows it automatically when present).
2. Expose a health endpoint if you want a dedicated connectivity probe. Today the "Backend online/offline" indicator is derived from the polled `/runs` request.
