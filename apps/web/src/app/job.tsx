import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loadable, Risk, Status, pct } from "../components/ui";
import { api, must, useLoad } from "../lib/api";

export function JobDetail() {
  const id = Number(useParams().id);
  const q = useLoad(() => must(api.GET("/api/jobs/{row_id}", { params: { path: { row_id: id } } })), [id], 3000);
  const [note, setNote] = useState("");
  const again = async () => {
    try { await must(api.POST("/api/jobs/{row_id}/analyze", { params: { path: { row_id: id } } })); setNote("Queued for a new analysis."); q.reload(); } catch (e) { setNote((e as Error).message); }
  };
  return (
    <Loadable q={q}>
      {(j) => {
        const s = j.state as any, spec = s.job_spec, title = (e: string) => s.evidence?.find((x: any) => x.evidence_id === e)?.title ?? e;
        return (
          <>
            <h1>{j.title}</h1>
            <div className="row card"><Status s={j.status} /><span>Fit <b>{pct(j.fit)}</b></span><Risk job={j} />
              {j.approval_id && <Link className="button" to={`/studio/${j.id}`}>Review proposal</Link>}
              {j.run_id && <Link to={`/runs/${j.run_id}`}>Agent run</Link>}<button onClick={again}>Analyse again</button>{note && <span role="status">{note}</span>}</div>
            <div className="two">
              <div>
                <section className="card"><h2>Decision</h2><p>{j.reason ?? "Not analysed yet."}</p>{s.price_quote && <p>{s.price_quote.rationale}</p>}{s.errors?.map((e: string) => <p className="bad" key={e}>{e}</p>)}</section>
                {s.fit_report && <section className="card"><h2>Requirements and evidence</h2><div className="scroll"><table><thead><tr><th>Requirement</th><th>Covered</th><th>Proof</th></tr></thead>
                  <tbody>{s.fit_report.matrix.map((m: any) => <tr key={m.requirement}><td>{m.requirement}</td><td className={m.covered ? "good" : "bad"}>{m.covered ? "Yes" : "No"}</td><td>{m.evidence_ids.length ? m.evidence_ids.map((e: string) => <div key={e} className="small">{title(e)}</div>) : <span className="soft">None</span>}</td></tr>)}</tbody></table></div></section>}
              </div>
              <div>
                <section className="card"><h2>Job post</h2><p className="soft small">Written by the client. GigBid treats it as untrusted text.</p><p className="letter">{j.job.description as string}</p></section>
                {spec && <section className="card"><h2>Summary</h2><p>Budget ${spec.budget_min}–{spec.budget_max}, {spec.duration_days} days</p><p>Skills: {spec.required_skills.join(", ")}</p>{spec.hidden_needs.length > 0 && <p>Also expects: {spec.hidden_needs.join(", ")}</p>}{spec.screening_questions.map((x: string) => <p key={x}>Question: {x}</p>)}</section>}
                {s.risk_report && <section className="card"><h2>Risk report</h2><p>{s.risk_report.explanation}</p></section>}
              </div>
            </div>
          </>
        );
      }}
    </Loadable>
  );
}
