import { useMemo } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, ArrowRight, FileCode2 } from "lucide-react";
import { AgentStrip } from "../../components/run/AgentStrip";
import { EventStream } from "../../components/run/EventStream";
import { StageCard } from "../../components/run/StageCard";
import { WorkflowGraph } from "../../components/run/WorkflowGraph";
import { Badge, Card, CardBody, CardHeader, EmptyState, ExternalButton, KV, Pill } from "../../components/ui";
import { useMaxRetries } from "../../hooks";
import { deriveAgents } from "../../lib/agents";
import { PHASE_LABELS } from "../../lib/events";
import { duration, isActive } from "../../lib/format";
import { useRun } from "./useRun";

const List = ({ items }: { items: string[] }) => <ul className="list-disc space-y-1 pl-5 text-sm text-fg/90 marker:text-subtle">{items.map((x, i) => <li key={i} className="break-words">{x}</li>)}</ul>;
const Label = ({ children }: { children: string }) => <p className="mb-1.5 text-2xs font-semibold uppercase tracking-wider text-subtle">{children}</p>;

export default function RunMonitor() {
  const { run, events } = useRun();
  const maxRetries = useMaxRetries();
  const agents = useMemo(() => (run ? deriveAgents(run.state, run.status, run.phase) : []), [run]);
  if (!run) return null;
  const s = run.state;
  const stages = s.stages ?? [];
  const plan = s.plan;
  const hasPlan = Boolean(plan.issue_summary);

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader title="Agent execution" description="State of each specialised agent, as reported by the backend." actions={isActive(run.status) ? <Badge status="running">In progress</Badge> : undefined} />
        <CardBody><AgentStrip agents={agents} /></CardBody>
      </Card>

      <Card>
        <CardHeader title="Workflow" description={`Engine: ${s.workflow_engine || "native"}`} />
        <CardBody><WorkflowGraph run={run} /></CardBody>
      </Card>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="min-w-0 space-y-5 lg:col-span-2">
          <Card>
            <CardHeader title="Plan" description="Produced by the Planner agent" />
            <CardBody className="space-y-5">
              {hasPlan ? (
                <>
                  <div><Label>Summary</Label><p className="text-sm">{plan.issue_summary}</p></div>
                  {plan.root_cause && <div><Label>Root cause</Label><p className="text-sm">{plan.root_cause}</p></div>}
                  {(plan.proposed_changes?.length ?? 0) > 0 && (
                    <div><Label>Proposed changes</Label>
                      <ul className="space-y-1.5">{plan.proposed_changes?.map((c, i) => <li key={i} className="flex gap-2.5 text-sm"><FileCode2 className="mt-0.5 h-4 w-4 shrink-0 text-subtle" /><span className="min-w-0"><span className="code-font break-all text-xs text-accent">{c.file}</span><span className="block text-muted">{c.description}</span></span></li>)}</ul>
                    </div>
                  )}
                  {(plan.acceptance_criteria?.length ?? 0) > 0 && <div><Label>Acceptance criteria</Label><List items={plan.acceptance_criteria ?? []} /></div>}
                  {plan.test_strategy && <div><Label>Test strategy</Label><p className="text-sm">{plan.test_strategy}</p></div>}
                  {(plan.risks?.length ?? 0) > 0 && <div><Label>Risks</Label><List items={plan.risks ?? []} /></div>}
                </>
              ) : <p className="py-4 text-center text-sm text-muted">{isActive(run.status) ? "The Planner has not finished yet." : "No plan was produced."}</p>}
              {s.context.length > 0 && (
                <div><Label>Retrieved context (RAG)</Label>
                  <ul className="space-y-1">{s.context.map((c) => <li key={c.citation} className="flex flex-wrap items-center gap-2 text-xs"><span className="code-font break-all">{c.citation}</span><Badge status={c.status} /><span className="text-subtle">{c.source}</span></li>)}</ul>
                </div>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Recent stages" description={stages.length ? `Latest of ${stages.length} recorded` : undefined} actions={stages.length > 4 ? <Link to="timeline" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">View all<ArrowRight className="h-3 w-3" /></Link> : undefined} />
            <CardBody className="space-y-2">
              {stages.length === 0 ? <EmptyState title="No stage records yet" hint="Stage details appear as each agent starts working." className="border-0 py-6" /> : stages.slice(-4).map((st) => <StageCard key={st.seq} stage={st} />)}
            </CardBody>
          </Card>
        </div>

        <div className="min-w-0 space-y-5">
          <Card>
            <CardHeader title="Run details" />
            <CardBody className="py-1">
              <dl>
                <KV k="Stage" v={PHASE_LABELS[run.phase] ?? (run.phase || "n/a")} />
                <KV k="Engine" v={s.workflow_engine || "native"} mono />
                <KV k="Duration" v={duration(s.duration_seconds)} />
                <KV k="Retries" v={maxRetries !== null ? `${s.retries_used} / ${maxRetries}` : s.retries_used} />
                <KV k="Review rounds" v={s.review_rounds > 0 || s.review.approved !== undefined ? s.review_rounds + 1 : "n/a"} />
                <KV k="Base branch" v={s.default_branch || "n/a"} mono />
                <KV k="Commit" v={(s.commit_sha || s.head_commit || "").slice(0, 8) || "n/a"} mono />
                <KV k="Tokens in / out" v={s.tokens.complete ? `${s.tokens.input.toLocaleString()} / ${s.tokens.output.toLocaleString()}` : "not reported"} />
                <KV k="Requested by" v={s.requested_by || "n/a"} />
              </dl>
              {(s.issue.labels?.length ?? 0) > 0 && <div className="flex flex-wrap gap-1.5 pb-3 pt-1">{s.issue.labels?.map((l) => <Pill key={l}>{l}</Pill>)}</div>}
              {s.issue.html_url && <div className="pb-3"><ExternalButton href={s.issue.html_url} className="w-full">View issue on GitHub</ExternalButton></div>}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="Live activity" actions={<Link to="timeline" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">Timeline<ArrowRight className="h-3 w-3" /></Link>} />
            <CardBody className="max-h-96 overflow-y-auto"><EventStream events={events.slice(-8)} /></CardBody>
          </Card>

          {s.diagnoses.length > 0 && (
            <Card>
              <CardHeader icon={<AlertTriangle className="h-4 w-4 text-warn" />} title="Debugger diagnoses" />
              <CardBody><p className="text-sm text-muted">{s.diagnoses.length} failure {s.diagnoses.length === 1 ? "diagnosis" : "diagnoses"} recorded. <Link to="tests" className="text-accent hover:underline">See the Tests view</Link>.</p></CardBody>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
