import { useState } from "react";
import { Bug, ChevronDown, FlaskConical, TimerOff } from "lucide-react";
import { Badge, Card, CardBody, CardHeader, CodeBlock, EmptyState, Notice, StatCard } from "../../components/ui";
import { cn } from "../../lib/cn";
import { duration, label } from "../../lib/format";
import type { TestRun } from "../../types";
import { useRun } from "./useRun";

const COUNT_COLOR: Record<string, string> = { passed: "bg-ok", failed: "bg-bad", errors: "bg-warn", skipped: "bg-subtle" };

function Metric({ k, v, tone }: { k: string; v: string; tone?: string }) {
  return <div className="rounded-lg bg-raised px-3 py-2 ring-1 ring-inset ring-line"><p className="text-2xs font-medium uppercase tracking-wider text-subtle">{k}</p><p className={cn("code-font mt-0.5 text-sm font-semibold", tone)}>{v}</p></div>;
}

function Execution({ t, defaultOpen }: { t: TestRun; defaultOpen: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  const counts = Object.entries(t.tests).filter(([, n]) => typeof n === "number");
  const total = counts.reduce((s, [, n]) => s + n, 0);
  const bad = t.status !== "passed";
  return (
    <Card className={cn(bad && "border-bad/30")}>
      <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open} className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-left">
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">
          <span className="text-sm font-semibold">Execution {t.seq + 1}</span>
          <Badge status={t.status} />
          {t.timed_out && <Badge status="timeout" />}
          {t.oom_killed && <Badge status="oom">Out of memory</Badge>}
          <span className="text-xs text-muted">attempt {t.attempt}</span>
        </div>
        <span className="code-font text-xs text-muted">exit {t.exit_code ?? "n/a"} · {duration(t.duration_seconds)}</span>
        <ChevronDown className={cn("h-4 w-4 text-subtle transition-transform duration-200", open && "rotate-180")} aria-hidden />
      </button>
      {open && (
        <CardBody className="animate-fade-in space-y-4 border-t border-line">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric k="Exit code" v={String(t.exit_code ?? "n/a")} tone={t.exit_code === 0 ? "text-ok" : t.exit_code === null ? undefined : "text-bad"} />
            <Metric k="Duration" v={duration(t.duration_seconds)} />
            <Metric k="Timeout" v={t.timed_out ? "Timed out" : "Within limit"} tone={t.timed_out ? "text-bad" : undefined} />
            <Metric k="Container" v={t.container ? t.container.slice(0, 12) : "n/a"} />
          </div>
          {total > 0 && (
            <div>
              <div className="mb-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">{counts.map(([k, n]) => <span key={k} className="flex items-center gap-1.5"><i className={cn("h-2 w-2 rounded-sm", COUNT_COLOR[k] ?? "bg-info")} />{label(k)} <b className="font-semibold text-fg">{n}</b></span>)}</div>
              <div className="flex h-2 overflow-hidden rounded-full bg-raised ring-1 ring-inset ring-line">{counts.map(([k, n]) => n > 0 && <div key={k} className={cn(COUNT_COLOR[k] ?? "bg-info", "transition-[flex-grow] duration-500")} style={{ flexGrow: n }} />)}</div>
            </div>
          )}
          {t.reason && <Notice tone={bad ? "bad" : "info"} icon={<TimerOff className="h-4 w-4" />}><p className="text-xs font-semibold uppercase tracking-wide text-subtle">{bad ? "Why it failed" : "Note"}</p><p className="mt-0.5 break-words text-sm">{t.reason}</p></Notice>}
          <CodeBlock code={t.output_tail || "(no output)"} lang="text" title="Test output (tail)" maxHeight="22rem" />
        </CardBody>
      )}
    </Card>
  );
}

export default function RunTests() {
  const { run } = useRun();
  if (!run) return null;
  const runs = run.state.test_runs;
  if (runs.length === 0) return <EmptyState icon={<FlaskConical className="h-5 w-5" />} title="No test executions yet" hint="Tests run inside an isolated Docker container once the Coder has made its first change." />;
  const last = runs[runs.length - 1];
  const totalSec = runs.reduce((s, t) => s + t.duration_seconds, 0);
  const diagnoses = run.state.diagnoses;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Executions" value={runs.length} icon={<FlaskConical className="h-4 w-4" />} />
        <StatCard label="Latest result" value={<span className={cn("text-2xl capitalize", last.status === "passed" ? "text-ok" : "text-bad")}>{label(last.status)}</span>} />
        <StatCard label="Total test time" value={duration(totalSec)} />
        <StatCard label="Retries used" value={run.state.retries_used} />
      </div>
      <div className="space-y-3">{runs.map((t, i) => <Execution key={t.seq} t={t} defaultOpen={i === runs.length - 1} />)}</div>
      {diagnoses.length > 0 && (
        <Card>
          <CardHeader icon={<Bug className="h-4 w-4" />} title="Debugger diagnoses" description="What the Debugger concluded after each failed execution." />
          <CardBody className="space-y-3">
            {diagnoses.map((d, i) => (
              <div key={i} className="rounded-lg border border-line bg-raised/40 p-3.5 text-sm">
                <div className="mb-2 flex flex-wrap items-center gap-2"><span className="text-xs font-semibold text-muted">#{i + 1}</span><Badge status={d.category} tone="amber" />{d.repeated && <Badge status="repeated" tone="red" />}<span className="text-2xs text-subtle">{d.used_llm ? "LLM-assisted" : "Rule-based"}</span></div>
                <p className="break-words font-medium">{d.root_cause}</p>
                {d.instructions && <p className="mt-1 break-words text-muted">{d.instructions}</p>}
                {d.files.length > 0 && <p className="code-font mt-2 break-all text-2xs text-accent">{d.files.join(", ")}</p>}
              </div>
            ))}
          </CardBody>
        </Card>
      )}
    </div>
  );
}
