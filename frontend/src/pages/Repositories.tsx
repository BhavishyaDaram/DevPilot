import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Calendar, DatabaseZap, FolderGit2, GitBranch, Plus, RefreshCw, Search as SearchIcon, Sparkles, Trash2 } from "lucide-react";
import { api, apiError } from "../api";
import { useAuth } from "../auth";
import { Async, Badge, Button, ButtonLink, Card, ConfirmDialog, EmptyState, ErrorState, Field, Input, Modal, PageHeader, Skeleton, Tooltip, useToast } from "../components/ui";
import { useAsync } from "../hooks";
import { cn } from "../lib/cn";
import { shortDate, since } from "../lib/format";
import type { Repo } from "../types";

const STRIPE: Record<string, string> = { ready: "bg-ok", fresh: "bg-ok", indexing: "bg-info animate-pulse", failed: "bg-bad", error: "bg-bad", stale: "bg-warn", partial: "bg-warn" };

function RepoCard({ repo: r, admin, onDelete }: { repo: Repo; admin: boolean; onDelete: (r: Repo) => void }) {
  const idx = r.index;
  return (
    <Card interactive className="relative flex flex-col overflow-hidden">
      <span className={cn("absolute inset-y-0 left-0 w-0.5", idx ? STRIPE[idx.status] ?? "bg-subtle" : "bg-line-strong")} aria-hidden />
      <div className="flex-1 p-4 pl-5">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="truncate text-xs text-muted">{r.owner}</p>
            <h3 className="truncate text-base font-semibold tracking-tight">{r.name}</h3>
          </div>
          {idx ? <Badge status={idx.status} /> : <Badge status="not indexed" tone="slate" />}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted">
          <span className="code-font inline-flex items-center gap-1.5"><GitBranch className="h-3.5 w-3.5 text-subtle" />{r.default_branch}</span>
          <span className="inline-flex items-center gap-1.5"><Calendar className="h-3.5 w-3.5 text-subtle" />Connected {shortDate(r.created_at)}</span>
        </div>
        <dl className="mt-4 grid grid-cols-3 gap-2">
          {[["Files", idx ? idx.files_indexed.toLocaleString() : "—"], ["Chunks", idx ? idx.chunks.toLocaleString() : "—"], ["Indexed", idx?.last_indexed_at ? since(idx.last_indexed_at) : "never"]].map(([k, v]) => (
            <div key={k} className="rounded-lg bg-raised px-2.5 py-2 ring-1 ring-inset ring-line"><dt className="text-2xs text-subtle">{k}</dt><dd className="mt-0.5 truncate text-sm font-semibold tabular-nums">{v}</dd></div>
          ))}
        </dl>
        {idx?.error && <p className="mt-3 line-clamp-2 break-words text-xs text-bad" title={idx.error}>{idx.error}</p>}
      </div>
      <div className="flex items-center gap-1.5 border-t border-line px-3 py-2.5">
        <ButtonLink to={`/new?repo=${r.id}`} size="sm" icon={<Sparkles className="h-3.5 w-3.5" />}>New task</ButtonLink>
        <Tooltip content="Index this repository"><ButtonLink to={`/indexing?repo=${r.id}`} variant="ghost" size="sm" aria-label={`Index ${r.owner}/${r.name}`} icon={<DatabaseZap className="h-4 w-4" />} /></Tooltip>
        <Tooltip content="Search code"><ButtonLink to={`/search?repo=${r.id}`} variant="ghost" size="sm" aria-label={`Search ${r.owner}/${r.name}`} icon={<SearchIcon className="h-4 w-4" />} /></Tooltip>
        {admin && <div className="ml-auto"><Tooltip content="Remove repository"><Button variant="ghost" size="sm" className="hover:text-bad" aria-label={`Remove ${r.owner}/${r.name}`} onClick={() => onDelete(r)} icon={<Trash2 className="h-4 w-4" />} /></Tooltip></div>}
      </div>
    </Card>
  );
}

export default function Repositories() {
  const { user } = useAuth();
  const toast = useToast();
  const repos = useAsync(() => api.repos());
  const [params, setParams] = useSearchParams();
  const [connectOpen, setConnectOpen] = useState(params.get("connect") === "1");
  const [owner, setOwner] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [target, setTarget] = useState<Repo | null>(null);
  const [filter, setFilter] = useState("");

  useEffect(() => { if (params.get("connect") === "1") { setConnectOpen(true); setParams({}, { replace: true }); } }, [params, setParams]);

  const list = repos.data ?? [];
  const shown = useMemo(() => list.filter((r) => `${r.owner}/${r.name}`.toLowerCase().includes(filter.toLowerCase())), [list, filter]);

  function onOwner(v: string) {   // allow pasting "owner/name"
    if (v.includes("/")) { const [o, n] = v.split("/"); setOwner(o.trim()); setName((n ?? "").trim()); } else setOwner(v);
  }
  async function add(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try { const r = await api.addRepo(owner.trim(), name.trim()); setOwner(""); setName(""); setConnectOpen(false); toast.success("Repository connected", `${r.owner}/${r.name} is ready to index.`); repos.reload(); }
    catch (err) { setError(apiError(err)); } finally { setBusy(false); }
  }
  async function remove() {
    if (!target) return;
    try { await api.deleteRepo(target.id); toast.success("Repository removed", `${target.owner}/${target.name} and its index were deleted.`); setTarget(null); repos.reload(); }
    catch (err) { setTarget(null); toast.error("Could not remove repository", apiError(err)); }
  }

  return (
    <>
      <PageHeader title="Repositories" description="Connect the GitHub repositories DevPilot may work on. The GitHub token lives only on the backend."
        actions={<><Button variant="secondary" icon={<RefreshCw className={cn("h-4 w-4", repos.loading && "animate-spin")} />} onClick={repos.reload}>Refresh</Button><Button icon={<Plus className="h-4 w-4" />} onClick={() => { setError(null); setConnectOpen(true); }}>Connect repository</Button></>} />

      {list.length > 3 && <div className="mb-4 max-w-sm"><Input icon={<SearchIcon className="h-4 w-4" />} placeholder="Filter repositories" aria-label="Filter repositories" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>}

      <Async state={repos} skeleton={<div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-52" />)}</div>}>
        {list.length === 0 ? (
          <EmptyState icon={<FolderGit2 className="h-5 w-5" />} title="No repositories connected" hint="Enter the owner and name of a GitHub repository you own. DevPilot verifies it with GitHub before connecting." action={<Button icon={<Plus className="h-4 w-4" />} onClick={() => setConnectOpen(true)}>Connect your first repository</Button>} />
        ) : shown.length === 0 ? <EmptyState title="No matching repositories" hint="Try a different search." /> : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{shown.map((r) => <RepoCard key={r.id} repo={r} admin={user?.role === "admin"} onDelete={setTarget} />)}</div>
        )}
      </Async>
      {repos.error && repos.data && <div className="mt-4"><ErrorState message={repos.error} onRetry={repos.reload} compact /></div>}

      <Modal open={connectOpen} onClose={() => setConnectOpen(false)} title="Connect a repository" description="DevPilot checks the repository with GitHub using the backend's token.">
        <form onSubmit={add} className="space-y-4 pb-4">
          <Field label="Owner" hint="Paste “owner/name” to fill both fields.">
            {(id) => <Input id={id} value={owner} onChange={(e) => onOwner(e.target.value)} placeholder="your-github-name" required data-autofocus autoComplete="off" />}
          </Field>
          <Field label="Repository">
            {(id) => <Input id={id} value={name} onChange={(e) => setName(e.target.value)} placeholder="my-test-repo" required autoComplete="off" />}
          </Field>
          {error && <ErrorState message={error} compact />}
          <div className="flex justify-end gap-2 pt-1">
            <Button variant="ghost" onClick={() => setConnectOpen(false)} disabled={busy}>Cancel</Button>
            <Button type="submit" loading={busy}>{busy ? "Checking GitHub..." : "Connect"}</Button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog open={target !== null} onClose={() => setTarget(null)} onConfirm={remove} tone="danger" confirmLabel="Remove repository" title={`Remove ${target?.owner}/${target?.name}?`}
        description="This deletes the repository's index from DevPilot. Run history is kept. The repository on GitHub is not touched." />
    </>
  );
}
