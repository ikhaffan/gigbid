import { useState } from "react";
import { Link } from "react-router-dom";
import { Loadable, Risk, Status, pct } from "../components/ui";
import { api, must, useLoad } from "../lib/api";

const FILTERS: Record<string, (s: string) => boolean> = {
  "To decide": (s) => ["awaiting_approval", "skip_suggested", "watching", "needs_attention", "queued", "analyzing"].includes(s),
  Skipped: (s) => ["skipped", "blocked", "rejected"].includes(s),
  All: () => true,
};

export function Inbox() {
  const q = useLoad(() => must(api.GET("/api/jobs")), [], 3000);
  const [filter, setFilter] = useState("To decide");
  const [minFit, setMinFit] = useState(0);
  const skip = async (id: number) => { await api.POST("/api/jobs/{row_id}/skip", { params: { path: { row_id: id } } }); q.reload(); };
  return (
    <>
      <h1>Job inbox</h1>
      <div className="row card">
        {Object.keys(FILTERS).map((f) => <button key={f} className={f === filter ? "primary" : ""} aria-pressed={f === filter} onClick={() => setFilter(f)}>{f}</button>)}
        <label style={{ margin: 0 }}>Minimum fit {minFit}% <input type="range" min={0} max={100} step={10} value={minFit} onChange={(e) => setMinFit(+e.target.value)} style={{ width: 120 }} /></label>
      </div>
      <Loadable q={q} empty="No jobs yet. The scout is searching, and new jobs appear here within a minute.">
        {(jobs) => {
          const shown = jobs.filter((j) => FILTERS[filter](j.status) && (j.fit ?? 1) * 100 >= minFit).sort((a, b) => +(b.status === "awaiting_approval") - +(a.status === "awaiting_approval"));
          if (!shown.length) return <p className="card soft">Nothing here. Try another filter.</p>;
          return shown.map((j) => (
            <article className="card" key={j.id} data-testid="job">
              <div className="row"><Link className="grow" to={`/jobs/${j.id}`}><b>{j.title}</b></Link><Status s={j.status} /></div>
              <div className="row small" style={{ margin: ".4rem 0" }}>
                <span>Fit <b>{pct(j.fit)}</b></span><Risk job={j} /><span className="soft">Budget ${j.budget_min}–{j.budget_max}</span>
                {j.price && <span>Suggested bid <b>${j.price}</b> for {j.connects} Connects</span>}
              </div>
              {j.reason && <p className="soft small" style={{ margin: ".2rem 0" }}>{j.reason}</p>}
              <div className="row">
                {j.status === "awaiting_approval" && <Link className="button" to={`/studio/${j.id}`}>Review proposal</Link>}
                {["awaiting_approval", "skip_suggested", "watching"].includes(j.status) && <button onClick={() => skip(j.id)}>Skip</button>}
              </div>
            </article>
          ));
        }}
      </Loadable>
    </>
  );
}
