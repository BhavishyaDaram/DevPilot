import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { PlayCircle, RefreshCw, Search as SearchIcon, Sparkles } from "lucide-react";
import { useRuns } from "../components/shell/RunsContext";
import { Badge, Button, ButtonLink, Card, EmptyState, ErrorState, Input, PageHeader, Skeleton, SortTh, Table, TableWrap, Tabs, Td, Th, Thead, Tr, type SortState } from "../components/ui";
import { useMaxRetries, useNow } from "../hooks";
import { PHASE_LABELS } from "../lib/events";
import { duration, isActive, runBucket, since, type RunBucket } from "../lib/format";
import type { RunSummary } from "../types";

type Filter = "all" | "active" | "approval" | "completed" | "failed";
type SortKey = "created" | "duration" | "retries" | "issue";

const FILTERS: { id: Filter; label: string }[] = [{ id: "all", label: "All" }, { id: "active", label: "Active" }, { id: "approval", label: "Awaiting approval" }, { id: "completed", label: "Completed" }, { id: "failed", label: "Failed" }];

export default function Runs() {
  const { runs, error, loading, reload } = useRuns();
  const maxRetries = useMaxRetries();
  const [filter, setFilter] = useState<Filter>("all");
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<SortState<SortKey>>({ key: "created", dir: "desc" });
  const list = runs ?? [];
  const now = useNow(1000);

  const dur = (r: RunSummary): number | null => r.duration_seconds ?? (isActive(r.status) ? (now - new Date(r.created_at).getTime()) / 1000 : null);
  const counts = useMemo(() => {
    const c: Record<Filter, number> = { all: list.length, active: 0, approval: 0, completed: 0, failed: 0 };
    for (const r of list) { const b: RunBucket = runBucket(r.status); if (b in c) c[b as Filter]++; }
    return c;
  }, [list]);

  const rows = useMemo(() => {
    const term = q.trim().toLowerCase();
    const f = list.filter((r) => (filter === "all" || runBucket(r.status) === filter) && (!term || `${r.id} ${r.title} ${r.owner}/${r.repo} #${r.issue_number} ${r.status}`.toLowerCase().includes(term)));
    const dir = sort.dir === "asc" ? 1 : -1;
    const val = (r: RunSummary): number | string => sort.key === "created" ? r.created_at : sort.key === "duration" ? r.duration_seconds ?? -1 : sort.key === "retries" ? r.retries_used : r.issue_number;
    return [...f].sort((a, b) => { const x = val(a), y = val(b); return (x < y ? -1 : x > y ? 1 : 0) * dir; });
  }, [list, filter, q, sort]);
  const retries = (r: RunSummary) => (maxRetries !== null ? `${r.retries_used} / ${maxRetries}` : String(r.retries_used));

  return (
    <>
      <PageHeader title="Agent runs" description="Every execution with its workflow phase, duration, retries and failure details."
        actions={<><Button variant="secondary" icon={<RefreshCw className="h-4 w-4" />} onClick={reload}>Refresh</Button><ButtonLink to="/new" icon={<Sparkles className="h-4 w-4" />}>New task</ButtonLink></>} />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Tabs label="Filter runs" value={filter} onChange={setFilter} items={FILTERS.map((f) => ({ ...f, count: counts[f.id] }))} />
        <div className="w-full sm:w-72"><Input icon={<SearchIcon className="h-4 w-4" />} placeholder="Search runs, issues, repositories" aria-label="Search runs" value={q} onChange={(e) => setQ(e.target.value)} /></div>
      </div>

      {error && runs === null ? <ErrorState message={error} onRetry={reload} />
        : loading && runs === null ? <div className="space-y-2">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-14" />)}</div>
        : rows.length === 0 ? (
          list.length === 0 ? <EmptyState icon={<PlayCircle className="h-5 w-5" />} title="No runs yet" hint="Create a task from a GitHub issue and DevPilot's agents will get to work." action={<ButtonLink to="/new">Create a task</ButtonLink>} />
            : <EmptyState title="No runs match" hint="Try another filter or search term." action={<Button variant="secondary" onClick={() => { setFilter("all"); setQ(""); }}>Clear filters</Button>} />
        ) : (
          <>
            <Card className="hidden md:block">
              <TableWrap>
                <Table>
                  <Thead><tr>
                    <SortTh k="issue" sort={sort} onSort={setSort}>Issue</SortTh><Th>Repository</Th><Th>Phase</Th><Th>Status</Th>
                    <SortTh k="retries" sort={sort} onSort={setSort}>Retries</SortTh><SortTh k="duration" sort={sort} onSort={setSort}>Duration</SortTh><Th>Tokens</Th><SortTh k="created" sort={sort} onSort={setSort}>Started</SortTh>
                  </tr></Thead>
                  <tbody>
                    {rows.map((r) => (
                      <Tr key={r.id}>
                        <Td className="max-w-sm">
                          <Link to={`/runs/${r.id}`} className="block font-medium hover:text-accent"><span className="text-muted">#{r.issue_number}</span> <span className="line-clamp-1">{r.title || "(loading)"}</span></Link>
                          <span className="code-font text-2xs text-subtle">{r.id}</span>
                          {r.error && <p className="mt-0.5 max-w-xs truncate text-xs text-bad" title={r.error}>{r.error}</p>}
                        </Td>
                        <Td className="whitespace-nowrap text-muted">{r.owner}/{r.repo}</Td>
                        <Td className="whitespace-nowrap text-xs text-muted">{PHASE_LABELS[r.phase] ?? (r.phase || "n/a")}</Td>
                        <Td><Badge status={r.status} /></Td>
                        <Td className="whitespace-nowrap tabular-nums text-muted">{retries(r)}</Td>
                        <Td className="whitespace-nowrap tabular-nums text-muted">{duration(dur(r))}</Td>
                        <Td className="whitespace-nowrap text-xs tabular-nums text-muted">{r.tokens?.complete ? `${r.tokens.input.toLocaleString()} / ${r.tokens.output.toLocaleString()}` : "n/a"}</Td>
                        <Td className="whitespace-nowrap text-muted">{since(r.created_at)}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              </TableWrap>
            </Card>

            <ul className="space-y-3 md:hidden" aria-label="Runs">
              {rows.map((r) => (
                <li key={r.id}>
                  <Link to={`/runs/${r.id}`} className="block rounded-xl border border-line bg-surface p-4 transition-colors active:bg-raised">
                    <div className="flex items-start justify-between gap-3"><p className="min-w-0 text-sm font-medium [overflow-wrap:anywhere]"><span className="text-muted">#{r.issue_number}</span> {r.title || "(loading)"}</p><Badge status={r.status} /></div>
                    <p className="mt-1 text-xs text-muted">{r.owner}/{r.repo}</p>
                    {r.error && <p className="mt-1.5 line-clamp-2 text-xs text-bad">{r.error}</p>}
                    <dl className="mt-3 grid grid-cols-3 gap-2 text-xs"><div><dt className="text-subtle">Phase</dt><dd className="truncate">{PHASE_LABELS[r.phase] ?? (r.phase || "n/a")}</dd></div><div><dt className="text-subtle">Duration</dt><dd>{duration(dur(r))}</dd></div><div><dt className="text-subtle">Retries</dt><dd>{retries(r)}</dd></div></dl>
                    <p className="mt-2 text-2xs text-subtle">Started {since(r.created_at)}</p>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
    </>
  );
}
