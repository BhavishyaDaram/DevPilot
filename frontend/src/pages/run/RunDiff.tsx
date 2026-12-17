import { FileDiff } from "lucide-react";
import DiffView from "../../components/DiffView";
import { Card, EmptyState, Notice, StatCard } from "../../components/ui";
import { parseUnifiedDiff } from "../../lib/diff";
import { useRun } from "./useRun";

export default function RunDiff() {
  const { run } = useRun();
  if (!run) return null;
  const d = run.state.diff;
  if (!d.diff) return <EmptyState icon={<FileDiff className="h-5 w-5" />} title="No code changes yet" hint="The diff appears after the Coder has edited files and the tests pass." />;
  const parsed = parseUnifiedDiff(d.diff);
  const add = parsed.reduce((n, f) => n + f.additions, 0);
  const del = parsed.reduce((n, f) => n + f.deletions, 0);
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Files changed" value={d.files?.length ?? parsed.length} />
        <StatCard label="Lines added" value={<span className="text-ok">+{add}</span>} />
        <StatCard label="Lines removed" value={<span className="text-bad">−{del}</span>} />
        <StatCard label="Changed lines" value={d.changed_lines ?? add + del} hint="As counted by the backend" />
      </div>
      {d.truncated && <Notice tone="warn">This diff was truncated by the backend. Some changes are not shown.</Notice>}
      <p className="text-sm text-muted">This is the exact diff the Reviewer inspected.</p>
      <Card className="border-0 bg-transparent shadow-none"><DiffView diff={d.diff} /></Card>
    </div>
  );
}
