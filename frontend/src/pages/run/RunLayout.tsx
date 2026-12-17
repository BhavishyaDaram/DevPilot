import { useState } from "react";
import { Link, Outlet, useLocation, useParams } from "react-router-dom";
import { ArrowLeft, Clock, FileDiff, FlaskConical, GitBranch, GitPullRequest, History, LayoutGrid, RotateCw, ShieldCheck, Zap } from "lucide-react";
import { api, apiError } from "../../api";
import { Badge, Button, CopyButton, ErrorState, ExternalButton, Notice, RouteTabs, Skeleton, useToast } from "../../components/ui";
import { useLiveRun, useNow } from "../../hooks";
import { PHASE_LABELS } from "../../lib/events";
import { duration, isActive, isResumable, label, needsApproval } from "../../lib/format";
import { ApprovalBar } from "./ApprovalBar";

function RunSkeleton() {
  return (
    <div className="space-y-5" aria-busy="true" aria-label="Loading run">
      <Skeleton className="h-4 w-24" /><Skeleton className="h-8 w-2/3" /><Skeleton className="h-10 w-full max-w-lg" />
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-36" />)}</div><Skeleton className="h-48" />
    </div>
  );
}

export default function RunLayout() {
  const { runId = "" } = useParams();
  const { pathname } = useLocation();
  const toast = useToast();
  const live = useLiveRun(runId);
  const now = useNow(1000);
  const [resuming, setResuming] = useState(false);

  if (live.loading && !live.run) return <RunSkeleton />;
  if (live.error && !live.run) return <ErrorState message={live.error} onRetry={live.refresh} />;
  if (!live.run) return null;
  const { run } = live;
  const s = run.state;
  const active = isActive(run.status);
  const elapsed = s.duration_seconds ?? (active ? (now - new Date(run.created_at).getTime()) / 1000 : null);

  async function resume() {
    setResuming(true);
    try { await api.resumeRun(run.id); toast.success("Run resumed", "The workflow continues from the failed step."); live.refresh(); }
    catch (e) { toast.error("Could not resume", apiError(e)); }
    finally { setResuming(false); }
  }

  const base = `/runs/${run.id}`;
  const tabs = [
    { to: base, label: "Monitor", icon: <LayoutGrid className="h-4 w-4" /> },
    { to: `${base}/timeline`, label: "Timeline", icon: <History className="h-4 w-4" /> },
    { to: `${base}/diff`, label: `Diff${s.diff.files?.length ? ` · ${s.diff.files.length}` : ""}`, icon: <FileDiff className="h-4 w-4" /> },
    { to: `${base}/tests`, label: `Tests${s.test_runs.length ? ` · ${s.test_runs.length}` : ""}`, icon: <FlaskConical className="h-4 w-4" /> },
    { to: `${base}/review`, label: "Review", icon: <ShieldCheck className="h-4 w-4" /> },
  ];

  return (
    <>
      <Link to="/runs" className="mb-3 inline-flex items-center gap-1.5 text-xs font-medium text-muted transition-colors hover:text-fg"><ArrowLeft className="h-3.5 w-3.5" />All runs</Link>
      <header className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-[18rem]">
          <div className="mb-2 flex flex-wrap items-center gap-2.5">
            <Badge status={run.status} />
            {active && <span className="flex items-center gap-1.5 rounded-full bg-info/10 px-2 py-0.5 text-2xs font-medium text-info ring-1 ring-inset ring-info/25"><span className={`h-1.5 w-1.5 rounded-full bg-info ${live.live ? "animate-pulse" : ""}`} />{live.live ? "Live" : "Updating"}</span>}
            <span className="text-xs text-muted">{PHASE_LABELS[run.phase] ?? label(run.phase || "queued")}</span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight [overflow-wrap:anywhere]"><span className="text-muted">#{run.issue_number}</span> {s.issue.title ?? ""}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
            <span className="font-medium text-fg/80">{s.owner}/{s.repo}</span>
            {s.branch && <span className="code-font inline-flex items-center gap-1"><GitBranch className="h-3 w-3" />{s.branch}</span>}
            <span className="code-font inline-flex items-center gap-1">run {run.id}<CopyButton text={run.id} label="Copy run ID" className="h-6 w-6" /></span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-4 rounded-lg bg-surface px-4 py-2 text-xs ring-1 ring-inset ring-line">
            <span className="flex items-center gap-1.5"><Clock className="h-3.5 w-3.5 text-subtle" /><span className="tabular-nums">{duration(elapsed)}</span></span>
            <span className="flex items-center gap-1.5"><Zap className="h-3.5 w-3.5 text-subtle" />{s.retries_used} {s.retries_used === 1 ? "retry" : "retries"}</span>
          </div>
          {s.issue.html_url && <ExternalButton href={s.issue.html_url} icon={<GitPullRequest className="h-3.5 w-3.5" />}>Issue</ExternalButton>}
        </div>
      </header>

      {needsApproval(run.status) && <ApprovalBar runId={run.id} status={run.status} onDone={live.refresh} />}
      {s.pr.html_url && <div className="mb-5"><Notice tone="ok" icon={<GitPullRequest className="h-4 w-4 text-ok" />}><span className="flex flex-wrap items-center justify-between gap-3">Pull request #{s.pr.number} {s.pr.created === false ? "already existed" : "opened"} on GitHub.<ExternalButton href={s.pr.html_url} variant="secondary">Open pull request</ExternalButton></span></Notice></div>}
      {s.error && (
        <div className="mb-5 space-y-3">
          <ErrorState message={`${label(run.status)}: ${s.error}`} />
          {isResumable(run.status) && <Button icon={<RotateCw className="h-4 w-4" />} loading={resuming} onClick={() => void resume()}>Resume failed run</Button>}
        </div>
      )}

      <RouteTabs label="Run sections" items={tabs} />
      <div key={pathname} className="animate-fade-in"><Outlet context={live} /></div>
    </>
  );
}
