import { useMemo } from "react";
import { Link } from "react-router-dom";
import { Activity, ArrowRight, BarChart3, Coins, DatabaseZap, FolderGit2, GitPullRequest, Plus, RefreshCw, Search as SearchIcon, ShieldCheck, Sparkles, Target, Timer } from "lucide-react";
import { api } from "../api";
import { useAuth } from "../auth";
import { ActivityChart, Donut } from "../components/charts";
import { AgentStrip } from "../components/run/AgentStrip";
import { EventStream } from "../components/run/EventStream";
import { useRuns } from "../components/shell/RunsContext";
import { Async, Badge, Button, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, Skeleton, StatCard, Table, TableWrap, Td, Th, Thead, Tr } from "../components/ui";
import { useAsync } from "../hooks";
import { deriveAgents } from "../lib/agents";
import { compact, duration, pct, runBucket, since } from "../lib/format";
import { averageDuration, dailyActivity, statusCounts, successRate, tokenTotals } from "../lib/stats";
import type { RunSummary } from "../types";

function greeting(): string {
  const h = new Date().getHours();
  return h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

/** Live pipeline + activity feed for the most relevant run (an active one if any, otherwise the newest). */
function LatestRun({ summary }: { summary: RunSummary }) {
  const key = [summary.id, summary.status, summary.phase];
  const run = useAsync(() => api.run(summary.id), key);
  const events = useAsync(() => api.events(summary.id, 0), key);
  const agents = useMemo(() => (run.data ? deriveAgents(run.data.state, run.data.status, run.data.phase) : []), [run.data]);
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader title="Agent status" description={`#${summary.issue_number} ${summary.title || ""} · ${summary.owner}/${summary.repo}`}
          actions={<><Badge status={summary.status} /><ButtonLink to={`/runs/${summary.id}`} variant="secondary" size="sm" icon={<ArrowRight className="h-3.5 w-3.5" />}>Open</ButtonLink></>} />
        <CardBody>
          {run.error && run.data === null ? <ErrorState message={run.error} onRetry={run.reload} compact />
            : run.data === null ? <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-24" />)}</div>
            : <AgentStrip agents={agents} compact />}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title="Recent activity" description="Latest events from this run" />
        <CardBody className="max-h-72 overflow-y-auto">
          {events.error && events.data === null ? <ErrorState message={events.error} onRetry={events.reload} compact />
            : events.data === null ? <div className="space-y-3">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-10" />)}</div>
            : <EventStream events={events.data.slice(-6)} />}
        </CardBody>
      </Card>
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const runsCtx = useRuns();
  const repos = useAsync(() => api.repos());
  const prs = useAsync(() => api.pullRequests());
  const list = useMemo(() => [...(runsCtx.runs ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at)), [runsCtx.runs]);
  const counts = useMemo(() => statusCounts(list), [list]);
  const daily = useMemo(() => dailyActivity(list, 14), [list]);
  const tokens = tokenTotals(list);
  const rate = successRate(list);
  const avgDur = averageDuration(list);
  const avgRetries = list.length ? list.reduce((s, r) => s + r.retries_used, 0) / list.length : null;
  const latest = list.find((r) => runBucket(r.status) === "active") ?? list[0];
  const ready = runsCtx.runs !== null;
  const refresh = () => { runsCtx.reload(); repos.reload(); prs.reload(); };
  const repoList = repos.data ?? [];

  return (
    <>
      <header className="mb-7 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted">{greeting()}, <span className="font-medium text-fg">{user?.username}</span></p>
          <h1 className="mt-1 text-3xl font-semibold tracking-tight">Control center</h1>
          <p className="mt-1.5 text-sm text-muted">{counts.approval > 0 ? <><span className="font-medium text-warn">{counts.approval} {counts.approval === 1 ? "run needs" : "runs need"} your approval.</span> Review and decide.</> : counts.active > 0 ? `${counts.active} agent ${counts.active === 1 ? "run is" : "runs are"} working right now.` : "Everything is quiet. Start a task from a GitHub issue."}</p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="secondary" icon={<RefreshCw className="h-4 w-4" />} onClick={refresh}>Refresh</Button>
          <ButtonLink to="/new" icon={<Sparkles className="h-4 w-4" />}>New task</ButtonLink>
        </div>
      </header>

      <div className="mb-5 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard label="Repositories" icon={<FolderGit2 className="h-4 w-4" />} to="/repositories" loading={repos.loading && !repos.data} value={repos.data ? repos.data.length : "n/a"} hint="Connected to DevPilot" />
        <StatCard label="Active runs" icon={<Activity className="h-4 w-4" />} tone="accent" to="/runs" loading={!ready && runsCtx.loading} value={ready ? counts.active : "n/a"} hint="Agents working now" />
        <StatCard label="Pending approvals" icon={<ShieldCheck className="h-4 w-4" />} tone={counts.approval > 0 ? "warn" : undefined} to="/runs" loading={!ready && runsCtx.loading} value={ready ? counts.approval : "n/a"} hint="Waiting for your decision" />
        <StatCard label="Pull requests" icon={<GitPullRequest className="h-4 w-4" />} tone="ok" to="/pull-requests" loading={prs.loading && !prs.data} value={prs.data ? prs.data.length : "n/a"} hint="Opened by DevPilot" />
      </div>

      <Card className="mb-5">
        <div className="grid divide-y divide-line sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x">
          {[
            { icon: Target, k: "Success rate", v: pct(rate), h: rate === null ? "No finished runs yet" : "Completed of finished runs" },
            { icon: Timer, k: "Avg. duration", v: duration(avgDur), h: avgDur === null ? "No durations reported" : "Per run" },
            { icon: BarChart3, k: "Avg. retries", v: avgRetries === null ? "n/a" : avgRetries.toFixed(1), h: "Debug-loop retries per run" },
            { icon: Coins, k: "Tokens used", v: tokens.reporting ? compact(tokens.input + tokens.output) : "n/a", h: tokens.reporting ? `${tokens.reporting} of ${tokens.total} runs reported usage` : "Token usage not reported" },
          ].map((s) => (
            <div key={s.k} className="flex items-center gap-3.5 p-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-raised text-muted ring-1 ring-inset ring-line"><s.icon className="h-4 w-4" /></span>
              <div className="min-w-0"><p className="text-xs text-muted">{s.k}</p><p className="text-xl font-semibold tabular-nums tracking-tight">{ready ? s.v : "…"}</p><p className="truncate text-2xs text-subtle">{s.h}</p></div>
            </div>
          ))}
        </div>
      </Card>

      <div className="mb-5 grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Execution activity" description="Runs started per day, last 14 days" />
          <CardBody>{ready ? <ActivityChart data={daily} /> : runsCtx.error ? <ErrorState message={runsCtx.error} onRetry={runsCtx.reload} compact /> : <Skeleton className="h-52" />}</CardBody>
        </Card>
        <Card>
          <CardHeader title="Workflow status" description="All runs by outcome" />
          <CardBody>
            {!ready ? <Skeleton className="h-36" /> : (
              <Donut center={<><span className="text-2xl font-semibold tabular-nums">{list.length}</span><span className="text-2xs text-subtle">runs</span></>}
                segments={[
                  { label: "Completed", value: counts.completed, color: "rgb(var(--ok))" },
                  { label: "Active", value: counts.active, color: "rgb(var(--info))" },
                  { label: "Awaiting approval", value: counts.approval, color: "rgb(var(--warn))" },
                  { label: "Failed", value: counts.failed, color: "rgb(var(--bad))" },
                  { label: "Other", value: counts.other, color: "rgb(var(--subtle))" },
                ]} />
            )}
          </CardBody>
        </Card>
      </div>

      {latest && <div className="mb-5"><LatestRun summary={latest} /></div>}

      <div className="mb-5 grid gap-5 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Recent runs" actions={<Link to="/runs" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">View all<ArrowRight className="h-3 w-3" /></Link>} />
          <Async state={{ data: runsCtx.runs, error: runsCtx.error, loading: runsCtx.loading, reload: runsCtx.reload }} skeleton={<CardBody className="space-y-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-10" />)}</CardBody>}>
            {list.length === 0 ? <CardBody><EmptyState title="No runs yet" hint="Connect a repository, index it, then create a task from a GitHub issue." action={<ButtonLink to="/new" icon={<Plus className="h-4 w-4" />}>Create first task</ButtonLink>} /></CardBody> : (
              <TableWrap>
                <Table>
                  <Thead><tr><Th>Issue</Th><Th>Repository</Th><Th>Status</Th><Th>Retries</Th><Th>Started</Th></tr></Thead>
                  <tbody>
                    {list.slice(0, 8).map((r) => (
                      <Tr key={r.id}>
                        <Td className="max-w-[18rem]"><Link className="block truncate font-medium hover:text-accent" to={`/runs/${r.id}`}><span className="text-muted">#{r.issue_number}</span> {r.title || "(loading)"}</Link></Td>
                        <Td className="text-muted">{r.owner}/{r.repo}</Td><Td><Badge status={r.status} /></Td><Td className="tabular-nums text-muted">{r.retries_used}</Td><Td className="text-muted">{since(r.created_at)}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              </TableWrap>
            )}
          </Async>
        </Card>

        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader title="Repository indexing" actions={<Link to="/indexing" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">Manage<ArrowRight className="h-3 w-3" /></Link>} />
            <CardBody className="space-y-3">
              {repos.error && !repos.data ? <ErrorState message={repos.error} onRetry={repos.reload} compact />
                : repos.loading && !repos.data ? <Skeleton className="h-20" />
                : repoList.length === 0 ? <p className="text-sm text-muted">No repositories connected yet.</p>
                : repoList.slice(0, 4).map((r) => (
                  <div key={r.id} className="flex items-center justify-between gap-3">
                    <div className="min-w-0"><p className="truncate text-sm font-medium">{r.owner}/{r.name}</p><p className="text-xs text-subtle">{r.index ? `${r.index.files_indexed} files · ${r.index.chunks} chunks${r.index.last_indexed_at ? ` · ${since(r.index.last_indexed_at)}` : ""}` : "Not indexed"}</p></div>
                    {r.index ? <Badge status={r.index.status} /> : <Badge status="not indexed" tone="slate" />}
                  </div>
                ))}
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Quick actions" />
            <CardBody className="grid grid-cols-2 gap-2">
              {[
                { to: "/new", icon: Sparkles, t: "New task" }, { to: "/repositories?connect=1", icon: Plus, t: "Connect repo" },
                { to: "/search", icon: SearchIcon, t: "Search code" }, { to: "/indexing", icon: DatabaseZap, t: "Index repo" },
              ].map((a) => <Link key={a.t} to={a.to} className="flex items-center gap-2.5 rounded-lg bg-raised px-3 py-2.5 text-sm font-medium ring-1 ring-inset ring-line transition hover:ring-accent/50"><a.icon className="h-4 w-4 text-accent" />{a.t}</Link>)}
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
