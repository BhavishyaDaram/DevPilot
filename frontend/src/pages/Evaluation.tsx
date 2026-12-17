import { Fragment, useMemo, useState } from "react";
import { AlertTriangle, BarChart3, ChevronDown, Clock, Coins, FileText, FlaskConical, Layers, Repeat, ShieldCheck, Target } from "lucide-react";
import { api } from "../api";
import { RateBars, type RateItem } from "../components/charts";
import { Async, Badge, Card, CardBody, CardHeader, CodeBlock, EmptyState, ErrorState, KV, Notice, PageHeader, Select, Skeleton, StatCard, Table, TableWrap, Tabs, Td, Th, Thead, Tr } from "../components/ui";
import { useAsync } from "../hooks";
import { cn } from "../lib/cn";
import { ci, duration, num, pct } from "../lib/format";
import type { Aggregate, ReportSummary } from "../types";

type Metric = "issue_resolution_rate" | "tests_passing_rate" | "first_attempt_success_rate" | "reviewer_acceptance_rate";
const METRICS: { id: Metric; label: string }[] = [{ id: "issue_resolution_rate", label: "Issue resolution" }, { id: "tests_passing_rate", label: "Tests passing" }, { id: "first_attempt_success_rate", label: "First attempt" }, { id: "reviewer_acceptance_rate", label: "Reviewer acceptance" }];
const reportLabel = (r: ReportSummary) => `${r.runner.name} · ${r.executor} · ${new Date(r.generated_at_utc).toLocaleDateString()}`;

function rateItems(a: Aggregate): RateItem[] {
  return [
    { label: "Issue resolution rate", value: a.issue_resolution_rate, ci: a.issue_resolution_ci95 },
    { label: "Tests-passing rate", value: a.tests_passing_rate, ci: a.tests_passing_ci95 },
    { label: "First-attempt success", value: a.first_attempt_success_rate },
    { label: "Reviewer acceptance", value: a.reviewer_acceptance_rate },
    { label: "Unrelated-file modification rate", value: a.unrelated_modification_rate, invert: true, hint: "Lower is better" },
    { label: "Sandbox failure rate", value: a.sandbox_failure_rate, invert: true, hint: "Lower is better" },
  ];
}

export default function Evaluation() {
  const reports = useAsync(() => api.reports());
  const [name, setName] = useState<string | null>(null);
  const [metric, setMetric] = useState<Metric>("issue_resolution_rate");
  const [only, setOnly] = useState<"all" | "failing">("all");
  const [open, setOpen] = useState<string | null>(null);
  const selected = name ?? reports.data?.[0]?.name ?? null;
  const summary = reports.data?.find((x) => x.name === selected);
  const full = useAsync(() => (selected ? api.report(selected) : Promise.resolve(null)), [selected]);
  const r = full.data;
  const a = r?.aggregate;

  const tasks = useMemo(() => (r?.tasks ?? []).filter((t) => only === "all" || t.regression.status !== "passed" || t.hidden.status !== "passed" || t.reviewer_approved === false), [r, only]);
  const compare = useMemo<RateItem[]>(() => (reports.data ?? []).map((x) => ({ label: reportLabel(x), value: x.aggregate[metric] })), [reports.data, metric]);

  return (
    <>
      <PageHeader title="Benchmark evaluation" description="Real reports from benchmarks/results. “n/a” means a metric was not measured for that runner. It is never shown as 0." />
      <Async state={reports} skeleton={<div className="space-y-4"><Skeleton className="h-10 w-80" /><div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div><Skeleton className="h-72" /></div>}>
        {(reports.data ?? []).length === 0 ? <EmptyState icon={<BarChart3 className="h-5 w-5" />} title="No benchmark reports yet" hint={<>Run <code className="code-font rounded bg-raised px-1.5 py-0.5 text-xs">cd backend &amp;&amp; python -m app.evaluation.cli run --runner noop --executor docker</code> to generate one.</>} /> : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div className="w-full max-w-md"><label htmlFor="report" className="mb-1.5 block text-xs font-medium text-muted">Report</label>
                <Select id="report" value={selected ?? ""} onChange={(e) => { setName(e.target.value); setOpen(null); }}>{(reports.data ?? []).map((x) => <option key={x.name} value={x.name}>{reportLabel(x)}</option>)}</Select></div>
              {r && <p className="text-xs text-muted">{r.runner.description}{r.executor.isolation ? ` · isolation: ${r.executor.isolation}` : ""}</p>}
            </div>

            {full.loading && !r && <Skeleton className="h-96" />}
            {full.error && !r && <ErrorState message={full.error} onRetry={full.reload} />}
            {r && a && (
              <>
                {r.caveats.length > 0 && <Notice tone="warn" icon={<AlertTriangle className="h-4 w-4 text-warn" />}><p className="mb-1 font-medium">Read this first</p><ul className="list-disc space-y-1 pl-5 text-muted">{r.caveats.map((c) => <li key={c} className="break-words">{c}</li>)}</ul></Notice>}

                <div className="grid grid-cols-2 gap-4 xl:grid-cols-6">
                  <StatCard label="Tasks" value={a.n_tasks} icon={<Layers className="h-4 w-4" />} />
                  <StatCard label="Issue resolution" value={pct(a.issue_resolution_rate)} icon={<Target className="h-4 w-4" />} tone="accent" hint={a.issue_resolution_ci95 ? `95% CI ${ci(a.issue_resolution_ci95)}` : undefined} />
                  <StatCard label="Tests passing" value={pct(a.tests_passing_rate)} icon={<FlaskConical className="h-4 w-4" />} tone="ok" hint={a.tests_passing_ci95 ? `95% CI ${ci(a.tests_passing_ci95)}` : undefined} />
                  <StatCard label="First attempt" value={pct(a.first_attempt_success_rate)} icon={<Repeat className="h-4 w-4" />} />
                  <StatCard label="Reviewer accepts" value={pct(a.reviewer_acceptance_rate)} icon={<ShieldCheck className="h-4 w-4" />} />
                  <StatCard label="Avg run time" value={a.avg_execution_seconds === null ? "n/a" : duration(a.avg_execution_seconds)} icon={<Clock className="h-4 w-4" />} />
                </div>

                <div className="grid gap-5 lg:grid-cols-3">
                  <Card className="lg:col-span-2"><CardHeader title="Rates" description="Whiskers show 95% confidence intervals where the backend provides them." /><CardBody><RateBars items={rateItems(a)} /></CardBody></Card>
                  <Card>
                    <CardHeader icon={<Coins className="h-4 w-4" />} title="Cost & efficiency" description="Per-task averages" />
                    <CardBody className="py-1"><dl>
                      <KV k="Average retries" v={num(a.avg_retries)} /><KV k="Tokens in / out" v={`${num(a.avg_input_tokens, 0)} / ${num(a.avg_output_tokens, 0)}`} />
                      <KV k="Estimated cost (USD)" v={a.avg_cost_usd === null ? "n/a" : `$${num(a.avg_cost_usd, 4)}`} /><KV k="Agent run time" v={a.avg_execution_seconds === null ? "n/a" : `${num(a.avg_execution_seconds, 3)} s`} />
                      <KV k="Unrelated files / task" v={num(a.avg_unrelated_files)} />
                    </dl></CardBody>
                  </Card>
                </div>

                {(reports.data ?? []).length > 1 && (
                  <Card>
                    <CardHeader title="Compare reports" description="The same metric across every saved report." actions={<Tabs label="Metric" value={metric} onChange={setMetric} items={METRICS} />} />
                    <CardBody><RateBars items={compare} /></CardBody>
                  </Card>
                )}

                <Card>
                  <CardHeader title={`Per-task results (${tasks.length}${only === "failing" ? ` of ${r.tasks.length}` : ""})`} actions={<Tabs label="Task filter" value={only} onChange={setOnly} items={[{ id: "all", label: "All" }, { id: "failing", label: "Needs attention" }]} />} />
                  <TableWrap>
                    <Table>
                      <Thead><tr><Th>Task</Th><Th>Category</Th><Th>Difficulty</Th><Th>Regression</Th><Th>Hidden tests</Th><Th>Reviewer</Th><Th>Retries</Th><Th>Unrelated</Th><Th><span className="sr-only">Details</span></Th></tr></Thead>
                      <tbody>
                        {tasks.length === 0 && <tr><td colSpan={9} className="px-4 py-8 text-center text-sm text-muted">No tasks to show.</td></tr>}
                        {tasks.map((t) => {
                          const detail = t.violations.length > 0 || t.unrelated_files.length > 0;
                          const isOpen = open === t.task_id;
                          return (
                            <Fragment key={t.task_id}>
                              <Tr className={cn(detail && "cursor-pointer")} onClick={detail ? () => setOpen(isOpen ? null : t.task_id) : undefined}>
                                <Td className="code-font text-xs">{t.task_id}</Td><Td className="text-muted">{t.category}</Td><Td className="text-muted">{t.difficulty}</Td>
                                <Td><Badge status={t.regression.status} /></Td><Td><Badge status={t.hidden.status} /></Td>
                                <Td className="text-muted">{t.reviewer_approved === null ? "n/a" : t.reviewer_approved ? "approved" : "rejected"}</Td><Td className="tabular-nums text-muted">{t.retries_used ?? "n/a"}</Td><Td className="tabular-nums text-muted">{t.unrelated_files.length}</Td>
                                <Td>{detail && <ChevronDown className={cn("h-4 w-4 text-subtle transition-transform", isOpen && "rotate-180")} aria-label={isOpen ? "Hide details" : "Show details"} />}</Td>
                              </Tr>
                              {isOpen && (
                                <tr className="bg-raised/40"><td colSpan={9} className="space-y-3 px-4 py-3 text-xs">
                                  {t.violations.length > 0 && <div><p className="mb-1 font-semibold text-bad">Violations</p><ul className="list-disc space-y-0.5 pl-5">{t.violations.map((v) => <li key={v} className="break-words">{v}</li>)}</ul></div>}
                                  {t.unrelated_files.length > 0 && <div><p className="mb-1 font-semibold text-warn">Unrelated files modified</p><ul className="code-font space-y-0.5">{t.unrelated_files.map((f) => <li key={f} className="break-all">{f}</li>)}</ul></div>}
                                </td></tr>
                              )}
                            </Fragment>
                          );
                        })}
                      </tbody>
                    </Table>
                  </TableWrap>
                </Card>

                {summary?.markdown && (
                  <Card>
                    <CardHeader icon={<FileText className="h-4 w-4" />} title="Full report (Markdown)" description="The raw report generated by the evaluation CLI." />
                    <CardBody><CodeBlock code={summary.markdown} lang="text" title={`${summary.name}.md`} maxHeight="26rem" /></CardBody>
                  </Card>
                )}
              </>
            )}
          </div>
        )}
      </Async>
    </>
  );
}
