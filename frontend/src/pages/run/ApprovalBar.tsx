import { useState } from "react";
import { Check, ShieldAlert, X } from "lucide-react";
import { api, apiError } from "../../api";
import { Button, Card, ConfirmDialog, ErrorState, Field, Modal, Textarea, useToast } from "../../components/ui";

/** Human approval workflow: approve (opens a PR) or reject with an optional reason. Uses the existing approve/reject endpoints. */
export function ApprovalBar({ runId, status, onDone }: { runId: string; status: string; onDone: () => void }) {
  const toast = useToast();
  const [approveOpen, setApproveOpen] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const retrying = status === "publish_failed";

  async function approve() {
    setError(null);
    try {
      await api.approve(runId);
      setApproveOpen(false);
      toast.success("Approved", "DevPilot is pushing the branch and opening the pull request.");
      onDone();
    } catch (e) { setApproveOpen(false); setError(apiError(e)); toast.error("Approval failed", apiError(e)); }
  }
  async function reject() {
    setBusy(true); setError(null);
    try {
      await api.reject(runId, reason);
      setRejectOpen(false);
      toast.info("Run rejected", "Nothing was pushed to GitHub.");
      onDone();
    } catch (e) { setError(apiError(e)); } finally { setBusy(false); }
  }

  return (
    <>
      <Card className="mb-5 overflow-hidden border-warn/40 bg-gradient-to-r from-warn/10 via-warn/5 to-transparent">
        <div className="flex flex-wrap items-center gap-4 p-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-warn/15 text-warn ring-1 ring-inset ring-warn/30"><ShieldAlert className="h-5 w-5" /></span>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-semibold">{retrying ? "Publishing failed: retry approval" : "Your approval is required"}</p>
            <p className="text-sm text-muted">{retrying ? "The earlier attempt to publish failed. You can approve again to retry." : "Tests passed and the independent review approved. Nothing has been pushed yet. Review the code changes, then decide."}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="danger" icon={<X className="h-4 w-4" />} onClick={() => { setError(null); setRejectOpen(true); }}>Reject</Button>
            <Button variant="success" icon={<Check className="h-4 w-4" />} onClick={() => setApproveOpen(true)}>Approve &amp; open PR</Button>
          </div>
        </div>
        {error && <div className="px-4 pb-4"><ErrorState message={error} compact /></div>}
      </Card>

      <ConfirmDialog open={approveOpen} onClose={() => setApproveOpen(false)} onConfirm={approve} title="Approve and open a pull request?" confirmLabel="Approve & open PR"
        description="DevPilot will push the branch and open a GitHub pull request for this change. It never merges and never pushes to the default branch." />

      <Modal open={rejectOpen} onClose={() => setRejectOpen(false)} title="Reject this run" description="The branch will not be pushed and no pull request will be opened."
        footer={<><Button variant="ghost" onClick={() => setRejectOpen(false)} disabled={busy}>Cancel</Button><Button variant="danger" loading={busy} onClick={() => void reject()}>Reject run</Button></>}>
        <Field label="Reason (optional)" hint="Shared with the team in the run history.">
          {(id) => <Textarea id={id} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. The fix changes unrelated files." data-autofocus />}
        </Field>
        {error && <div className="mt-3"><ErrorState message={error} compact /></div>}
      </Modal>
    </>
  );
}
