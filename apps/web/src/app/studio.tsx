import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApprovalPanel } from "../components/ApprovalPanel";
import { EvidenceHover, Loadable, Status, pct } from "../components/ui";
import { api, must, useLoad } from "../lib/api";

export function Studio() {
  const id = Number(useParams().id);
  const q = useLoad(() => must(api.GET("/api/jobs/{row_id}", { params: { path: { row_id: id } } })), [id], 2500);
  const [text, setText] = useState<string>();
  const [editing, setEditing] = useState(false);
  const [note, setNote] = useState("");
  const s = q.data?.state as any, letter: string | undefined = s?.proposal_draft?.cover_letter;
  useEffect(() => { if (letter !== undefined) setText((t) => t ?? letter); }, [letter]);
  async function regenerate(i: number) {
    const parts = (text ?? "").split("\n\n");
    try {
      const r = await must(api.POST("/api/jobs/{row_id}/paragraph", { params: { path: { row_id: id } }, body: { index: i, current: text ?? "" } }));
      parts[i] = r.text;
      setText(parts.join("\n\n"));
    } catch (e) { setNote((e as Error).message); }
  }
  return (
    <Loadable q={q}>
      {(j) => {
        if (!s.proposal_draft) return <p className="card">There is no draft for this job. <Link to={`/jobs/${id}`}>See why</Link></p>;
        const cur = text ?? letter!, d = s.proposal_draft, issues = [...(s.critique?.reasons ?? []), ...(s.compliance_verdict?.violations ?? [])], preview = s.approval?.preview;
        return (
          <>
            <h1>Proposal studio</h1>
            <div className="row card"><Link className="grow" to={`/jobs/${id}`}><b>{j.title}</b></Link><Status s={j.status} /></div>
            {note && <p className="card" role="status">{note}</p>}
            <div className="two">
              <div>
                <section className="card">
                  <div className="row"><h2 className="grow">Cover letter</h2>{j.approval_id && <button onClick={() => setEditing(!editing)}>{editing ? "Show evidence" : "Edit"}</button>}</div>
                  {editing ? <><textarea aria-label="Cover letter text" value={cur} onChange={(e) => setText(e.target.value)} />
                    <p className="soft small">Replace one paragraph with another piece of evidence:</p><div className="row">{cur.split("\n\n").map((_, i) => <button key={i} onClick={() => regenerate(i)}>Paragraph {i + 1}</button>)}</div></>
                    : <EvidenceHover text={cur} claims={d.claims} evidence={s.evidence} />}
                  <p className="soft small">Underlined sentences are claims. Point at one, or tab to it, to see the proof.</p>
                </section>
                {d.screening_answers.length > 0 && <section className="card"><h2>Screening answers</h2>{d.screening_answers.map((a: string, i: number) => <div key={i}><b>{s.job_spec.screening_questions[i]}</b><EvidenceHover text={a} claims={d.claims} evidence={s.evidence} /></div>)}</section>}
                {j.approval_id && !note.startsWith("Approved") && !note.startsWith("Rejected") && <ApprovalPanel id={j.approval_id} original={letter!} text={cur} sendLabel="submit" done={(m) => { setNote(m); setEditing(false); q.reload(); }} />}
              </div>
              <div>
                <section className="card"><h2>What will be sent</h2><p>Bid <b>${s.price_quote.amount}</b>, costs <b>{preview?.connects_cost ?? s.price_quote.connects_cost} Connects</b></p><p className="soft small">{s.price_quote.rationale}</p></section>
                <section className="card"><h2>Checks</h2>
                  <p className={s.critique?.passed ? "good" : "warn"}>Critic: {s.critique?.passed ? "passed" : "has comments"}</p>
                  <p className={s.compliance_verdict?.allowed ? "good" : "bad"}>Compliance: {s.compliance_verdict?.allowed ? "allowed" : "blocked"}</p>
                  {issues.map((x: string) => <p className="warn small" key={x}>{x}</p>)}
                  <p className="small">Unsupported claims: {pct(s.claim_stats.before)} in the first draft, {pct(s.claim_stats.after)} now</p>
                  <p className="small">{s.risk_report.explanation}</p></section>
              </div>
            </div>
          </>
        );
      }}
    </Loadable>
  );
}
