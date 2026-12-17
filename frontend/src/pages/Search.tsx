import { useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { Braces, Code2, FileCode2, Search as SearchIcon, SlidersHorizontal, Sparkles } from "lucide-react";
import { api, apiError } from "../api";
import { ScoreBar } from "../components/charts";
import { Badge, Button, ButtonLink, Card, CodeBlock, CopyButton, EmptyState, ErrorState, Field, Input, PageHeader, Pill, Select, Skeleton } from "../components/ui";
import { useAsync } from "../hooks";
import type { SearchHit } from "../types";

function HitCard({ h, rank }: { h: SearchHit; rank: number }) {
  const symbol = [h.class_name, h.function_name].filter(Boolean).join(".");
  return (
    <Card className="animate-fade-up overflow-hidden" style={{ animationDelay: `${Math.min(rank, 8) * 40}ms` }}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-accent/10 text-2xs font-bold text-accent">{rank + 1}</span>
          <FileCode2 className="h-4 w-4 shrink-0 text-subtle" />
          <span className="code-font min-w-0 truncate text-xs font-medium" title={h.file_path}>{h.file_path}</span>
          <span className="code-font shrink-0 text-xs text-subtle">L{h.start_line}–{h.end_line}</span>
          <CopyButton text={h.citation} label="Copy citation" />
        </div>
        <ScoreBar score={h.score} />
      </div>
      <div className="flex flex-wrap items-center gap-2 px-4 pt-3">
        <Pill>{h.language}</Pill><Pill>{h.chunk_type}</Pill>
        {symbol && <span className="code-font inline-flex items-center gap-1 text-xs text-accent"><Braces className="h-3 w-3" />{symbol}</span>}
      </div>
      <div className="p-4 pt-3"><CodeBlock code={h.text_as_indexed} lang={h.language} title={h.citation} lineNumbers startLine={h.start_line} maxHeight="18rem" /></div>
    </Card>
  );
}

export default function Search() {
  const repos = useAsync(() => api.repos());
  const [params, setParams] = useSearchParams();
  const [repoId, setRepoId] = useState<string>(params.get("repo") ?? "");
  const [q, setQ] = useState(params.get("q") ?? "");
  const [language, setLanguage] = useState("");
  const [chunkType, setChunkType] = useState("");
  const [path, setPath] = useState("");
  const [topK, setTopK] = useState(8);
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [lastQuery, setLastQuery] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const autoRan = useRef(false);

  const list = repos.data ?? [];
  const selected = repoId ? Number(repoId) : list[0]?.id ?? null;
  const repo = list.find((r) => r.id === selected);

  async function run(query: string) {
    if (selected === null || !query.trim()) return;
    setBusy(true); setError(null);
    try {
      const res = await api.search(selected, query.trim(), { language: language || undefined, chunk_type: chunkType || undefined, path_prefix: path.trim() || undefined, top_k: topK });
      setHits(res); setLastQuery(query.trim());
    } catch (err) { setError(apiError(err)); setHits(null); } finally { setBusy(false); }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); setParams(q.trim() ? { ...(repoId ? { repo: repoId } : {}), q: q.trim() } : {}, { replace: true }); void run(q); };

  // Deep links from the command palette (?q=...) run once as soon as repositories are known.
  useEffect(() => {
    if (!autoRan.current && selected !== null && params.get("q")) { autoRan.current = true; void run(params.get("q") ?? ""); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);

  return (
    <>
      <PageHeader title="RAG search" description="Semantic code search over your indexed repositories. This is the same retrieval the Planner and Coder use." />
      {repos.error && !repos.data ? <ErrorState message={repos.error} onRetry={repos.reload} /> : list.length === 0 && !repos.loading ? (
        <EmptyState icon={<SearchIcon className="h-5 w-5" />} title="No repositories to search" hint="Connect and index a repository first." action={<ButtonLink to="/repositories?connect=1">Connect a repository</ButtonLink>} />
      ) : (
        <>
          <form onSubmit={submit} className="mb-6 space-y-4">
            <Input inputSize="lg" icon={<SearchIcon className="h-5 w-5" />} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Describe what you're looking for, e.g. “where is email validation handled?”" aria-label="Search query" autoFocus
              trailing={<Button type="submit" size="sm" loading={busy} disabled={!q.trim() || selected === null}>Search</Button>} className="pr-24" />
            <Card className="p-4">
              <div className="mb-3 flex items-center gap-2 text-xs font-medium text-muted"><SlidersHorizontal className="h-3.5 w-3.5" />Filters</div>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                <Field label="Repository" className="lg:col-span-1">{(id) => <Select id={id} value={selected ?? ""} onChange={(e) => setRepoId(e.target.value)}>{list.map((r) => <option key={r.id} value={r.id}>{r.owner}/{r.name}</option>)}</Select>}</Field>
                <Field label="Language">{(id) => <Select id={id} value={language} onChange={(e) => setLanguage(e.target.value)}><option value="">Any language</option><option>python</option><option>javascript</option><option>typescript</option><option>markdown</option></Select>}</Field>
                <Field label="Chunk type">{(id) => <Select id={id} value={chunkType} onChange={(e) => setChunkType(e.target.value)}><option value="">Any chunk</option><option>function</option><option>method</option><option>class</option><option>module</option><option>doc</option></Select>}</Field>
                <Field label="Path prefix">{(id) => <Input id={id} value={path} onChange={(e) => setPath(e.target.value)} placeholder="src/api/" />}</Field>
                <Field label={`Top results: ${topK}`}>{(id) => <input id={id} type="range" min={1} max={20} value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="mt-2.5 h-2 w-full cursor-pointer accent-[rgb(var(--accent))]" />}</Field>
              </div>
            </Card>
          </form>

          {error && <ErrorState message={error} onRetry={() => void run(q)} />}
          {busy && <div className="space-y-4" aria-busy="true" aria-label="Searching">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-56" />)}</div>}
          {!busy && !error && hits === null && (
            <EmptyState icon={<Sparkles className="h-5 w-5" />} title="Search your codebase by meaning" hint={<>Ask in plain English. Results are ranked by semantic similarity{repo ? <> within <span className="code-font text-fg">{repo.owner}/{repo.name}</span></> : ""}.{repo && !repo.index && " This repository has not been indexed yet."}</>} />
          )}
          {!busy && hits !== null && (
            hits.length === 0 ? <EmptyState icon={<Code2 className="h-5 w-5" />} title="No matches" hint="Try different wording, remove filters, or make sure the repository is indexed." /> : (
              <div className="space-y-4">
                <p className="flex items-center gap-2 text-sm text-muted"><Badge status="passed" tone="blue">{hits.length}</Badge>results for <span className="font-medium text-fg">“{lastQuery}”</span></p>
                {hits.map((h, i) => <HitCard key={h.citation + h.score} h={h} rank={i} />)}
              </div>
            )
          )}
        </>
      )}
    </>
  );
}
