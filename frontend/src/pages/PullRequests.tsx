import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, GitBranch, GitPullRequest, RefreshCw, Search as SearchIcon, ShieldAlert } from "lucide-react";
import { api } from "../api";
import { useRuns } from "../components/shell/RunsContext";
import { Async, Badge, Button, Card, CardBody, CardHeader, EmptyState, ExternalButton, Input, PageHeader, Skeleton, Table, TableWrap, Td, Th, Thead, Tr } from "../components/ui";
import { useAsync } from "../hooks";
import { runBucket, shortDate, since } from "../lib/format";

export default function PullRequests() {
  const prs = useAsync(() => api.pullRequests());
  const { runs, reload: reloadRuns } = useRuns();
  const [q, setQ] = useState("");
  const status = useMemo(() => new Map((runs ?? []).map((r) => [r.id, r.status])), [runs]);
  const waiting = (runs ?? []).filter((r) => runBucket(r.status) === "approval");
  const rows = useMemo(() => {
    const t = q.trim().toLowerCase();
    return [...(prs.data ?? [])].sort((a, b) => b.created_at.localeCompare(a.created_at)).filter((p) => !t || `${p.title} ${p.repo} #${p.issue_number} ${p.branch} ${p.number ?? ""}`.toLowerCase().includes(t));
  }, [prs.data, q]);

  return (
    <>
      <PageHeader title="Pull requests" description="DevPilot only opens a pull request after you approve it. It never merges and never pushes to the default branch."
        actions={<Button variant="secondary" icon={<RefreshCw className="h-4 w-4" />} onClick={() => { prs.reload(); reloadRuns(); }}>Refresh</Button>} />

      {waiting.length > 0 && (
        <Card className="mb-6 border-warn/40 bg-gradient-to-r from-warn/10 to-transparent">
          <CardHeader icon={<ShieldAlert className="h-4 w-4 text-warn" />} title={`Waiting for your approval (${waiting.length})`} className="border-warn/20" />
          <CardBody className="p-2">
            <ul>{waiting.map((r) => (
              <li key={r.id}><Link to={`/runs/${r.id}`} className="flex items-center justify-between gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors hover:bg-warn/10">
                <span className="min-w-0 truncate"><span className="font-medium">#{r.issue_number} {r.title}</span> <span className="text-muted">· {r.owner}/{r.repo}</span></span>
                <span className="flex shrink-0 items-center gap-1 text-xs font-medium text-accent">Review<ArrowUpRight className="h-3.5 w-3.5" /></span>
              </Link></li>))}
            </ul>
          </CardBody>
        </Card>
      )}

      <Card>
        <CardHeader title="Opened pull requests" actions={<div className="hidden w-56 sm:block"><Input icon={<SearchIcon className="h-4 w-4" />} className="h-8 text-xs" placeholder="Filter" aria-label="Filter pull requests" value={q} onChange={(e) => setQ(e.target.value)} /></div>} />
        <Async state={prs} skeleton={<CardBody className="space-y-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-12" />)}</CardBody>}>
          {(prs.data ?? []).length === 0 ? <CardBody><EmptyState icon={<GitPullRequest className="h-5 w-5" />} title="No pull requests yet" hint="Approve a finished run to open one on GitHub." /></CardBody>
            : rows.length === 0 ? <CardBody><p className="py-6 text-center text-sm text-muted">No pull requests match “{q}”.</p></CardBody> : (
              <>
                <TableWrap className="hidden md:block">
                  <Table>
                    <Thead><tr><Th>Pull request</Th><Th>Repository</Th><Th>Issue</Th><Th>Branch</Th><Th>Run status</Th><Th>Opened</Th><Th><span className="sr-only">Actions</span></Th></tr></Thead>
                    <tbody>{rows.map((p) => (
                      <Tr key={p.id}>
                        <Td className="max-w-xs"><a className="flex items-center gap-2 font-medium hover:text-accent" href={p.url} target="_blank" rel="noreferrer noopener"><GitPullRequest className="h-4 w-4 shrink-0 text-ok" /><span className="truncate"><span className="text-muted">#{p.number ?? "?"}</span> {p.title}</span></a></Td>
                        <Td className="whitespace-nowrap text-muted">{p.repo}</Td>
                        <Td className="whitespace-nowrap"><Link className="text-muted hover:text-accent" to={`/runs/${p.run_id}`}>#{p.issue_number}</Link></Td>
                        <Td><span className="code-font inline-flex max-w-[14rem] items-center gap-1.5 truncate text-xs text-muted"><GitBranch className="h-3 w-3 shrink-0" />{p.branch}</span></Td>
                        <Td>{status.get(p.run_id) ? <Badge status={status.get(p.run_id) as string} /> : <span className="text-xs text-subtle">n/a</span>}</Td>
                        <Td className="whitespace-nowrap text-muted" title={shortDate(p.created_at)}>{since(p.created_at)}</Td>
                        <Td className="text-right"><ExternalButton href={p.url} icon={<ArrowUpRight className="h-3.5 w-3.5" />}>Open on GitHub</ExternalButton></Td>
                      </Tr>))}
                    </tbody>
                  </Table>
                </TableWrap>
                <ul className="divide-y divide-line md:hidden">{rows.map((p) => (
                  <li key={p.id} className="space-y-2 p-4">
                    <p className="text-sm font-medium [overflow-wrap:anywhere]"><span className="text-muted">#{p.number ?? "?"}</span> {p.title}</p>
                    <p className="text-xs text-muted">{p.repo} · issue #{p.issue_number} · {since(p.created_at)}</p>
                    <p className="code-font break-all text-2xs text-subtle">{p.branch}</p>
                    <ExternalButton href={p.url} icon={<ArrowUpRight className="h-3.5 w-3.5" />}>Open on GitHub</ExternalButton>
                  </li>))}
                </ul>
              </>
            )}
        </Async>
      </Card>
    </>
  );
}
