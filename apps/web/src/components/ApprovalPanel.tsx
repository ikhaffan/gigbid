import { useState } from "react";
import { api, must } from "../lib/api";

/** Approve, edit or reject. The decision resumes the interrupted graph thread. */
export function ApprovalPanel({ id, original, text, sendLabel, done }: { id: number; original: string; text: string; sendLabel: string; done: (m: string) => void }) {
  const [reason, setReason] = useState("");
  const [rejecting, setRejecting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const edited = text.trim() !== original.trim();
  async function decide(action: "approve" | "edit" | "reject") {
    setBusy(true);
    setError("");
    try {
      await must(api.POST("/api/approvals/{approval_id}/decide", { params: { path: { approval_id: id } }, body: { action, cover_letter: action === "edit" ? text : null, reason: action === "reject" ? reason : null } }));
      done(action === "reject" ? "Rejected. Nothing was sent." : "Approved. GigBid is sending it now.");
    } catch (e) { setError((e as Error).message); setBusy(false); }
  }
  return (
    <section className="card" aria-label="Approval">
      {rejecting ? (
        <>
          <label>Why do you reject it?<input value={reason} onChange={(e) => setReason(e.target.value)} autoFocus placeholder="For example: price too low" /></label>
          <div className="row"><button className="primary" disabled={busy || !reason.trim()} onClick={() => decide("reject")}>Confirm rejection</button><button onClick={() => setRejecting(false)}>Back</button></div>
        </>
      ) : (
        <div className="row"><button className="primary" disabled={busy || !text.trim()} onClick={() => decide(edited ? "edit" : "approve")}>{edited ? `Save edit and ${sendLabel}` : `Approve and ${sendLabel}`}</button><button disabled={busy} onClick={() => setRejecting(true)}>Reject</button></div>
      )}
      {error && <p className="bad" role="alert">{error}</p>}
    </section>
  );
}
