import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Cpu, DatabaseZap, FileCode2, GitBranch, GitCommit, Layers, Play, RefreshCw, RotateCcw, Timer } from "lucide-react";
import { api, apiError } from "../api";
import { Async, Badge, Button, Card, CardBody, CardHeader, ConfirmDialog, CopyButton, EmptyState, ErrorState, ButtonLink, PageHeader, Select, Skeleton, Table, TableWrap, Td, Th, Thead, Tr, useToast } from "../components/ui";
import { useAsync } from "../hooks";
import { cn } from "../lib/cn";
import { dateTime, since } from "../lib/format";
import type { Repo } from "../types";

const HINT: Record<string, string> = {
  ready: "The index is up to date and ready for retrieval.", fresh: "The index is up to date and ready for retrieval.",
  indexing: "Indexing is in progress. This page refreshes automatically.", stale: "The repository has changed since the last index. Re-index to catch up.",
  failed: "The last indexing attempt failed. See the error below.", error: "The last indexing attempt failed. See the error below.",
};

function Metric({ icon, k, v, sub, mono }: { icon: React.ReactNode; k: string; v: React.ReactNode; sub?: React.ReactNode; mono?: boolean }) {
  return (
    <div className="rounded-xl bg-raised p-3.5 ring-1 ring-inset ring-line">
      <div className="mb-2 flex items-center gap-2 text-xs text-muted"><span className="text-subtle">{icon}</span>{k}</div>
      <div className={cn("truncate text-lg font-semibold tabular-nums tracking-tight", mono && "code-font text-base")}>{v}</div>
      {sub && <div className="mt-0.5 truncate text-2xs text-subtle">{sub}</div>}
    </div>
  );
}

function Detail({ repo: r, dim, onStart }: { repo: Repo; dim: number | undefined; onStart: (id: number, reset: boolean) => Promise<void> }) {
  const [reset, setReset] = useState(false);
  const [starting, setStarting] = useState(false);
  const idx = r.index;
  const running = idx?.status === "indexing";
  return (
    <>
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4 p-5">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-semibold tracking-tight">{r.owner}/{r.name}</h2>{idx ? <Badge status={idx.status} /> : <Badge status="not indexed" tone="slate" />}</div>
            <p className="mt-1.5 text-sm text-muted">{idx ? HINT[idx.status] ?? "" : "This repository has not been indexed yet. Index it to enable semantic code search and better agent context."}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button icon={running ? <RefreshCw className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />} disabled={running} loading={starting} onClick={() => { setStarting(true); void onStart(r.id, false).finally(() => setStarting(false)); }}>{running ? "Indexing..." : idx ? "Re-index (incremental)" : "Start indexing"}</Button>
            {idx && <Button variant="secondary" icon={<RotateCcw className="h-4 w-4" />} disabled={running} onClick={() => setReset(true)}>Reset &amp; rebuild</Button>}
          </div>
        </div>
        {running && <div className="relative h-1 overflow-hidden bg-line" role="progressbar" aria-label="Indexing in progress"><div className="absolute inset-y-0 w-1/3 animate-[shimmer_1.2s_infinite] bg-gradient-to-r from-transparent via-info to-transparent" /></div>}
      </Card>

      {idx?.error && <ErrorState message={idx.error} />}

      {idx && (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
          <Metric icon={<FileCode2 className="h-4 w-4" />} k="Files indexed" v={idx.files_indexed.toLocaleString()} />
          <Metric icon={<Layers className="h-4 w-4" />} k="Chunks generated" v={idx.chunks.toLocaleString()} sub="in pgvector" />
          <Metric icon={<Cpu className="h-4 w-4" />} k="Embedding model" v={idx.embedding_model || "n/a"} sub={dim ? `${dim} dimensions` : undefined} mono />
          <Metric icon={<GitBranch className="h-4 w-4" />} k="Branch" v={idx.branch || "n/a"} mono />
          <Metric icon={<GitCommit className="h-4 w-4" />} k="Commit" v={<span className="inline-flex items-center gap-1">{idx.commit_sha.slice(0, 8) || "n/a"}{idx.commit_sha && <CopyButton text={idx.commit_sha} label="Copy full commit SHA" />}</span>} mono />
          <Metric icon={<Timer className="h-4 w-4" />} k="Last indexed" v={idx.last_indexed_at ? since(idx.last_indexed_at) : "never"} sub={idx.last_indexed_at ? dateTime(idx.last_indexed_at) : undefined} />
        </div>
      )}

      <ConfirmDialog open={reset} onClose={() => setReset(false)} tone="danger" confirmLabel="Delete index & rebuild" title="Rebuild the index from scratch?"
        description="This deletes the repository's existing index and re-embeds every file. Needed after changing the embedding model." onConfirm={async () => { await onStart(r.id, true); setReset(false); }} />
    </>
  );
}

export default function Indexing() {
  const toast = useToast();
  const repos = useAsync(() => api.repos());
  const settings = useAsync(() => api.settings());
  const [params, setParams] = useSearchParams();
  const list = repos.data ?? [];
  const selected = list.find((r) => String(r.id) === params.get("repo")) ?? list[0];
  const anyIndexing = list.some((r) => r.index?.status === "indexing");
  const reload = repos.reload;

  useEffect(() => {   // refresh while any repository is being indexed
    if (!anyIndexing) return;
    const t = setInterval(reload, 2000);
    return () => clearInterval(t);
  }, [anyIndexing, reload]);

  async function start(id: number, reset: boolean) {
    try { await api.indexRepo(id, reset); toast.success(reset ? "Rebuild started" : "Indexing started", "Progress updates automatically."); reload(); }
    catch (e) { toast.error("Could not start indexing", apiError(e)); }
  }

  return (
    <>
      <PageHeader title="Indexing" description="Code is chunked by function and class with line numbers, embedded, and stored in PostgreSQL + pgvector. Re-indexing only processes changed files."
        actions={<Button variant="secondary" icon={<RefreshCw className={cn("h-4 w-4", repos.loading && "animate-spin")} />} onClick={reload}>Refresh</Button>} />
      <Async state={repos} skeleton={<div className="space-y-4"><Skeleton className="h-28" /><div className="grid grid-cols-2 gap-3 xl:grid-cols-6">{[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-24" />)}</div></div>}>
        {list.length === 0 || !selected ? <EmptyState icon={<DatabaseZap className="h-5 w-5" />} title="Nothing to index" hint="Connect a repository first." action={<ButtonLink to="/repositories?connect=1">Connect a repository</ButtonLink>} /> : (
          <div className="space-y-5">
            <div className="max-w-sm">
              <label htmlFor="repo-select" className="mb-1.5 block text-xs font-medium text-muted">Repository</label>
              <Select id="repo-select" value={selected.id} onChange={(e) => setParams({ repo: e.target.value }, { replace: true })}>{list.map((r) => <option key={r.id} value={r.id}>{r.owner}/{r.name}</option>)}</Select>
            </div>
            <Detail key={selected.id} repo={selected} dim={settings.data?.embedding_dimension} onStart={start} />
            {list.length > 1 && (
              <Card>
                <CardHeader title="All repositories" />
                <CardBody className="p-0">
                  <TableWrap>
                    <Table>
                      <Thead><tr><Th>Repository</Th><Th>Status</Th><Th>Files</Th><Th>Chunks</Th><Th>Last indexed</Th></tr></Thead>
                      <tbody>{list.map((r) => (
                        <Tr key={r.id} className={cn("cursor-pointer", r.id === selected.id && "bg-accent/5")} onClick={() => setParams({ repo: String(r.id) }, { replace: true })}>
                          <Td className="font-medium">{r.owner}/{r.name}</Td><Td>{r.index ? <Badge status={r.index.status} /> : <Badge status="not indexed" tone="slate" />}</Td>
                          <Td className="tabular-nums text-muted">{r.index?.files_indexed ?? "—"}</Td><Td className="tabular-nums text-muted">{r.index?.chunks ?? "—"}</Td><Td className="text-muted">{r.index?.last_indexed_at ? since(r.index.last_indexed_at) : "never"}</Td>
                        </Tr>))}
                      </tbody>
                    </Table>
                  </TableWrap>
                </CardBody>
              </Card>
            )}
          </div>
        )}
      </Async>
    </>
  );
}
