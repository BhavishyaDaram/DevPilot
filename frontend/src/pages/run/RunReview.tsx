import type { ReactNode } from "react";
import { AlertOctagon, CheckCircle2, FileQuestion, Lock, ShieldCheck, ShieldX, XCircle } from "lucide-react";
import { Badge, Card, CardBody, CardHeader, EmptyState, KV } from "../../components/ui";
import { cn } from "../../lib/cn";
import { label } from "../../lib/format";
import { useRun } from "./useRun";

function FindingCard({ title, icon, items, tone }: { title: string; icon: ReactNode; items: string[] | undefined; tone: string }) {
  const list = items ?? [];
  return (
    <Card>
      <CardHeader icon={icon} title={title} actions={<span className={cn("rounded-full px-2 text-xs font-semibold tabular-nums", list.length ? tone : "bg-raised text-subtle")}>{list.length}</span>} />
      <CardBody>
        {list.length === 0 ? <p className="flex items-center gap-2 text-sm text-muted"><CheckCircle2 className="h-4 w-4 text-ok" />None reported</p> : <ul className="space-y-2.5">{list.map((x, i) => <li key={i} className="flex gap-2.5 text-sm"><span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-current opacity-50" /><span className="break-words">{x}</span></li>)}</ul>}
      </CardBody>
    </Card>
  );
}

export default function RunReview() {
  const { run } = useRun();
  if (!run) return null;
  const r = run.state.review;
  if (r.approved === undefined) return <EmptyState icon={<ShieldCheck className="h-5 w-5" />} title="Not reviewed yet" hint="The independent Reviewer runs after the tests pass." />;
  const checks = Object.entries(r.checks ?? {});
  const failing = checks.filter(([, ok]) => !ok).length;
  return (
    <div className="space-y-5">
      <Card className={cn("overflow-hidden", r.approved ? "border-ok/30" : "border-bad/30")}>
        <div className={cn("flex flex-wrap items-start gap-4 p-5", r.approved ? "bg-gradient-to-r from-ok/10 to-transparent" : "bg-gradient-to-r from-bad/10 to-transparent")}>
          <span className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-xl ring-1 ring-inset", r.approved ? "bg-ok/15 text-ok ring-ok/30" : "bg-bad/15 text-bad ring-bad/30")}>{r.approved ? <ShieldCheck className="h-6 w-6" /> : <ShieldX className="h-6 w-6" />}</span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-3"><h2 className="text-lg font-semibold">{r.approved ? "Reviewer approved this change" : "Reviewer rejected this change"}</h2><Badge status={r.approved ? "approved" : "review_rejected"} /></div>
            {r.review_summary && <p className="mt-2 max-w-3xl break-words text-sm text-muted">{r.review_summary}</p>}
          </div>
          <dl className="w-full min-w-[12rem] sm:w-auto">
            <KV k="Review rounds" v={run.state.review_rounds + 1} />
            <KV k="LLM verdict" v={r.llm_approved === null || r.llm_approved === undefined ? "n/a" : r.llm_approved ? "Approved" : "Rejected"} />
          </dl>
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-3">
        <FindingCard title="Issues found" icon={<AlertOctagon className="h-4 w-4 text-warn" />} items={r.issues_found} tone="bg-warn/15 text-warn" />
        <FindingCard title="Security concerns" icon={<Lock className="h-4 w-4 text-bad" />} items={r.security_concerns} tone="bg-bad/15 text-bad" />
        <FindingCard title="Missing tests" icon={<FileQuestion className="h-4 w-4 text-info" />} items={r.missing_tests} tone="bg-info/15 text-info" />
      </div>

      <Card>
        <CardHeader title="Validation checks" description="Automated backend checks. The LLM cannot override these." actions={checks.length > 0 ? <span className={cn("text-xs font-medium", failing ? "text-bad" : "text-ok")}>{failing ? `${failing} failing` : "All passing"}</span> : undefined} />
        <CardBody>
          {checks.length === 0 ? <p className="text-sm text-muted">No automated checks were recorded.</p> : (
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {checks.map(([k, ok]) => (
                <li key={k} className={cn("flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm ring-1 ring-inset", ok ? "bg-ok/5 ring-ok/20" : "bg-bad/5 ring-bad/25")}>
                  {ok ? <CheckCircle2 className="h-4 w-4 shrink-0 text-ok" /> : <XCircle className="h-4 w-4 shrink-0 text-bad" />}
                  <span className="min-w-0 flex-1 capitalize">{label(k)}</span>
                  <span className={cn("text-2xs font-semibold", ok ? "text-ok" : "text-bad")}>{ok ? "PASS" : "FAIL"}</span>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
