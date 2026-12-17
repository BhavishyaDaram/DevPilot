import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { AlertTriangle, ArrowRight, Check, CircleDot, ExternalLink, GitPullRequestArrow, Hash, MessageSquare, Rocket, Search as SearchIcon, User } from "lucide-react";
import { api, apiError } from "../api";
import { Async, Badge, Button, ButtonLink, Card, CardBody, CardHeader, EmptyState, ErrorState, ExternalButton, Field, Input, Notice, PageHeader, Pill, Select, Skeleton, Tabs, useToast } from "../components/ui";
import { useAsync } from "../hooks";
import { cn } from "../lib/cn";
import { PHASE_LABELS, PHASES } from "../lib/events";
import { dateTime, since } from "../lib/format";
import type { GitHubIssue } from "../types";

const STEPS: [string, string][] = [
  ["Plan", "The Planner reads the issue and retrieves relevant code."],
  ["Code", "The Coder edits files on a new branch."],
  ["Test", "Tests run in an isolated, network-less Docker sandbox, with automatic debugging retries."],
  ["Review", "An independent Reviewer checks the diff and the backend validates it."],
  ["Approve", "You decide. Nothing is pushed until you approve."],
];

export default function NewTask() {
  const nav = useNavigate();
  const toast = useToast();
  const [params] = useSearchParams();
  const repos = useAsync(() => api.repos());
  const [repoId, setRepoId] = useState<number | null>(params.get("repo") ? Number(params.get("repo")) : null);
  const [state, setState] = useState<"open" | "closed">("open");
  const [issueNo, setIssueNo] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const list = repos.data ?? [];
  const selected = repoId ?? list[0]?.id ?? null;
  const repo = list.find((r) => r.id === selected);
  const issues = useAsync(() => (selected === null ? Promise.resolve<GitHubIssue[]>([]) : api.issues(selected, state)), [selected, state]);

  useEffect(() => { setIssueNo(""); setError(null); }, [selected, state]);
  useEffect(() => { if (!issueNo && issues.data && issues.data.length > 0) setIssueNo(String(issues.data[0].number)); }, [issues.data, issueNo]);

  const shown = useMemo(() => (issues.data ?? []).filter((i) => `${i.number} ${i.title} ${i.labels.join(" ")}`.toLowerCase().includes(filter.toLowerCase())), [issues.data, filter]);
  const num = Number(issueNo);
  const valid = Number.isInteger(num) && num > 0;
  const issue = valid ? (issues.data ?? []).find((i) => i.number === num) : undefined;

  async function start() {
    if (selected === null || !valid) return;
    setBusy(true); setError(null);
    try { const run = await api.startRun(selected, num); toast.success("DevPilot is on it", `Started a run for issue #${num}.`); nav(`/runs/${run.id}`); }
    catch (err) { setError(apiError(err)); setBusy(false); }
  }

  if (repos.loading && !repos.data) return <Skeleton className="h-96" />;
  if (repos.error && !repos.data) return <ErrorState message={repos.error} onRetry={repos.reload} />;
  if (list.length === 0) return <EmptyState title="Connect a repository first" hint="Connect a repository, index it, then come back to start a task." action={<ButtonLink to="/repositories?connect=1">Connect a repository</ButtonLink>} />;

  return (
    <>
      <PageHeader title="New task" description="Pick a GitHub issue. DevPilot plans, edits, tests in Docker and reviews, then waits for your approval before anything is pushed." />
      <div className="grid gap-6 lg:grid-cols-5">
        <div className="space-y-4 lg:col-span-3">
          <Card>
            <CardHeader title="1. Choose an issue" />
            <CardBody className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Repository">{(id) => <Select id={id} value={selected ?? ""} onChange={(e) => setRepoId(Number(e.target.value))}>{list.map((r) => <option key={r.id} value={r.id}>{r.owner}/{r.name}</option>)}</Select>}</Field>
                <Field label="Issue number" hint="Pick from the list or type one.">{(id) => <Input id={id} icon={<Hash className="h-4 w-4" />} type="number" min={1} value={issueNo} onChange={(e) => setIssueNo(e.target.value)} placeholder="42" />}</Field>
              </div>
              {repo && !repo.index && <Notice tone="warn" icon={<AlertTriangle className="h-4 w-4 text-warn" />}>This repository is not indexed. DevPilot will work without code search context, which usually gives worse results. <Link className="font-medium text-accent underline" to={`/indexing?repo=${repo.id}`}>Index it first</Link>.</Notice>}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <Tabs label="Issue state" value={state} onChange={setState} items={[{ id: "open", label: "Open" }, { id: "closed", label: "Closed" }]} />
                <div className="w-full sm:w-56"><Input icon={<SearchIcon className="h-4 w-4" />} className="h-8 text-xs" placeholder="Filter issues" aria-label="Filter issues" value={filter} onChange={(e) => setFilter(e.target.value)} /></div>
              </div>
              <Async state={issues} skeleton={<div className="space-y-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16" />)}</div>}>
                {(issues.data ?? []).length === 0 ? <EmptyState className="py-8" title={`No ${state} issues`} hint="Create an issue on GitHub, or type an issue number above." />
                  : shown.length === 0 ? <p className="py-6 text-center text-sm text-muted">No issues match “{filter}”.</p> : (
                    <ul className="max-h-[28rem] space-y-2 overflow-y-auto pr-1" aria-label="Issues">
                      {shown.map((i) => {
                        const on = i.number === num;
                        return (
                          <li key={i.number}>
                            <button type="button" aria-pressed={on} onClick={() => setIssueNo(String(i.number))} className={cn("flex w-full items-start gap-3 rounded-lg border p-3 text-left transition-all duration-150", on ? "border-accent/60 bg-accent/5 shadow-glow" : "border-line bg-surface hover:border-line-strong hover:bg-raised/50")}>
                              <span className={cn("mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full ring-1 ring-inset", on ? "bg-accent text-accent-fg ring-accent" : "ring-line-strong")}>{on && <Check className="h-3 w-3" />}</span>
                              <div className="min-w-0 flex-1">
                                <p className="break-words text-sm font-medium"><span className="text-muted">#{i.number}</span> {i.title}</p>
                                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
                                  <span className="inline-flex items-center gap-1"><User className="h-3 w-3" />{i.author}</span>
                                  <span className="inline-flex items-center gap-1"><MessageSquare className="h-3 w-3" />{i.comments}</span><span>{since(i.created_at)}</span>
                                  {i.labels.map((l) => <Pill key={l}>{l}</Pill>)}
                                </div>
                              </div>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
              </Async>
            </CardBody>
          </Card>
        </div>

        <div className="space-y-4 lg:sticky lg:top-20 lg:col-span-2 lg:self-start">
          <Card>
            <CardHeader title="2. Issue preview" />
            <CardBody>
              {!valid ? <p className="py-6 text-center text-sm text-muted">Select an issue to preview it.</p> : issue ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2"><span className="inline-flex items-center gap-1 text-sm font-semibold text-muted"><CircleDot className="h-4 w-4" />#{issue.number}</span><Badge status={issue.state} tone={issue.state === "open" ? "green" : "slate"} /></div>
                  <h3 className="break-words text-base font-semibold leading-snug">{issue.title}</h3>
                  {issue.labels.length > 0 && <div className="flex flex-wrap gap-1.5">{issue.labels.map((l) => <Pill key={l}>{l}</Pill>)}</div>}
                  {issue.body && <p className="max-h-40 overflow-y-auto whitespace-pre-wrap break-words rounded-lg bg-raised p-3 text-xs text-muted">{issue.body}</p>}
                  <dl className="grid grid-cols-2 gap-3 text-xs">
                    <div><dt className="text-subtle">Author</dt><dd className="mt-0.5 font-medium">{issue.author}</dd></div>
                    <div><dt className="text-subtle">Comments</dt><dd className="mt-0.5 font-medium">{issue.comments}</dd></div>
                    <div className="col-span-2"><dt className="text-subtle">Opened</dt><dd className="mt-0.5 font-medium">{dateTime(issue.created_at)}</dd></div>
                  </dl>
                  {!issue.body && <p className="text-2xs text-subtle">The full issue description is read by the Planner when the run starts.</p>}
                  <ExternalButton href={issue.html_url} icon={<ExternalLink className="h-3.5 w-3.5" />}>View on GitHub</ExternalButton>
                </div>
              ) : <p className="py-4 text-sm text-muted">Issue #{num} isn't in the loaded list. DevPilot will fetch it from GitHub when the run starts.</p>}
            </CardBody>
          </Card>

          <Card className="overflow-hidden border-accent/30">
            <div className="bg-gradient-to-br from-accent/10 via-transparent to-transparent">
              <CardHeader title="3. Start the workflow" className="border-accent/15" />
              <CardBody className="space-y-4">
                <ol className="space-y-2.5">{STEPS.map(([t, d], i) => <li key={t} className="flex gap-3 text-xs"><span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent/15 text-2xs font-bold text-accent">{i + 1}</span><span><b className="font-semibold text-fg">{t}.</b> <span className="text-muted">{d}</span></span></li>)}</ol>
                {error && <ErrorState message={error} compact />}
                <Button size="lg" className="w-full" loading={busy} disabled={!valid || selected === null} onClick={() => void start()} icon={<Rocket className="h-4 w-4" />}>{busy ? "Validating & starting..." : valid ? `Start DevPilot on issue #${num}` : "Select an issue to start"}{!busy && valid && <ArrowRight className="h-4 w-4" />}</Button>
                <p className="flex items-center justify-center gap-1.5 text-2xs text-subtle"><GitPullRequestArrow className="h-3 w-3" />{PHASES.length} workflow stages · {PHASE_LABELS.approval} required</p>
              </CardBody>
            </div>
          </Card>
        </div>
      </div>
    </>
  );
}
