import React, { useEffect, useState } from "react";
import { CheckCircle, CheckSquare, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Badge, Button, Card, CardContent, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

export function ApprovalsPage() {
  const { lastEventTick, user } = useAuth();
  const [approvals, setApprovals] = useState<any[]>([]);
  const [notes, setNotes] = useState("Verified warehouse capacity and safe corridor availability.");
  const [feedback, setFeedback] = useState("");

  const load = async () => {
    const res = await api.get<any[]>("/approvals");
    setApprovals(res);
  };

  useEffect(() => {
    load();
  }, [lastEventTick]);

  const handleDecision = async (approvalId: string, approved: boolean) => {
    setFeedback("");
    try {
      const res = await api.post(`/approvals/${approvalId}/decision`, {
        approved,
        decision_notes: notes,
      });
      const wf = res.workflow_resumption;
      setFeedback(
        `Approval ${approvalId} marked '${res.approval.approval_status}'. ` +
          (wf ? `Workflow resumption: ${wf.status || "executed"}.` : "")
      );
      await load();
    } catch (err: any) {
      setFeedback(`Action blocked: ${err.message}`);
    }
  };

  const canApprove = user?.role_name === "admin" || user?.role_name === "emergency_manager";

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Human-in-the-Loop Approval Centre</h1>
        <p className="text-sm text-slate-400">
          AI agents pause before procurement, high-volume reservations, and vehicle dispatch. Only an Emergency Manager or Admin can authorize execution.
        </p>
      </div>

      {!canApprove && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-200">
          Signed in as role <strong>{user?.role_name}</strong>. Read-only view: only <code>emergency_manager</code> or <code>admin</code> can approve or reject.
        </div>
      )}

      <Card>
        <CardHeader><CardTitle className="text-sm">Reviewer Decision Note</CardTitle></CardHeader>
        <CardContent>
          <Input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Audit justification note..." />
        </CardContent>
      </Card>

      {feedback && (
        <div className="rounded-lg border border-sky-500/40 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">{feedback}</div>
      )}

      <div className="space-y-3">
        {approvals.map((a) => (
          <Card key={a.approval_id} className={a.approval_status === "pending" ? "border-amber-500/40" : ""}>
            <CardContent className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div className="space-y-1 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <CheckSquare className="h-4 w-4 text-sky-400" />
                  <span className="font-mono font-semibold text-slate-100">{a.approval_id}</span>
                  <Badge className={a.approval_status === "pending" ? "bg-amber-500/20 text-amber-300 border-amber-500/30" : a.approval_status === "approved" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" : "bg-rose-500/20 text-rose-300 border-rose-500/30"}>
                    {a.approval_status}
                  </Badge>
                  {a.workflow_thread_id && <Badge className="bg-purple-500/15 text-purple-300 border-purple-500/30">LangGraph {a.workflow_thread_id}</Badge>}
                </div>
                <div className="text-slate-200">{a.justification}</div>
                <div className="text-slate-400">
                  Requested by <strong>{a.requested_by}</strong> &middot; Order: <span className="font-mono">{a.order_id}</span>
                  {a.reviewed_by && <> &middot; Reviewed by <strong>{a.reviewed_by}</strong> ({a.decision_notes})</>}
                </div>
              </div>

              {a.approval_status === "pending" && (
                <div className="flex items-center gap-2 shrink-0">
                  <Button size="sm" variant="success" disabled={!canApprove} onClick={() => handleDecision(a.approval_id, true)}>
                    <CheckCircle className="h-3.5 w-3.5" /> Approve &amp; Dispatch
                  </Button>
                  <Button size="sm" variant="danger" disabled={!canApprove} onClick={() => handleDecision(a.approval_id, false)}>
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </Button>
                </div>
              )}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
