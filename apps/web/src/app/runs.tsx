import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Loadable, Status } from "../components/ui";
import { api, must, streamRun, useLoad, type S } from "../lib/api";

export function Runs() {
  const q = useLoad(() => must(api.GET("/api/runs")), [], 4000);
  return (
    <>
      <h1>Agent runs</h1>
      <Loadable q={q} empty="No runs yet.">
        {(runs) => <div className="card scroll"><table><thead><tr><th>Run</th><th>Status</th><th>Time</th><th>Tokens</th><th>Cost</th></tr></thead>
          <tbody>{runs.map((r) => <tr key={r.id}><td><Link to={`/runs/${r.id}`}>{r.id}</Link></td><td><Status s={r.status} /></td><td>{(r.ms / 1000).toFixed(1)} s</td><td>{r.tokens}</td><td>${r.cost.toFixed(4)}</td></tr>)}</tbody></table></div>}
      </Loadable>
    </>
  );
}

export function Run() {
  const id = useParams().id!;
  const [events, setEvents] = useState<S["RunEvent"][]>([]);
  const [status, setStatus] = useState("");
  const [note, setNote] = useState("");
  const [round, setRound] = useState(0);
  const q = useLoad(() => must(api.GET("/api/runs/{run_id}", { params: { path: { run_id: id } } })), [id, status]);
  const cps = useLoad(() => must(api.GET("/api/runs/{run_id}/checkpoints", { params: { path: { run_id: id } } })), [id, status]);
  useEffect(() => {
    const stop = new AbortController();
    setEvents([]);
    streamRun(id, 0, (ev, d) => (ev === "node" ? setEvents((x) => [...x, d]) : setStatus(d.status)), stop.signal).catch((e) => { if (!stop.signal.aborted) setNote(e.message); });
    return () => stop.abort();
  }, [id, round]);
  async function replay(checkpoint_id: string) {
    try { await must(api.POST("/api/runs/{run_id}/replay/{checkpoint_id}", { params: { path: { run_id: id, checkpoint_id } } })); setNote("Replay queued. New steps appear at the end."); setTimeout(() => setRound((n) => n + 1), 1500); } catch (e) { setNote((e as Error).message); }
  }
  return (
    <>
      <h1>Agent run</h1>
      <div className="row card">{status && <Status s={status} />}<span className="small">Trace id <code>{q.data?.trace_id}</code></span>{q.data?.error && <span className="bad">{q.data.error}</span>}{note && <span role="status">{note}</span>}</div>
      <div className="two">
        <ol className="card timeline" aria-live="polite">{events.map((e) => { const { node: _n, ms, tokens, model, ...rest } = e.data as any; return <li key={e.id}><b>{e.node}</b> <span className="soft small">{ms} ms{model ? `, ${model}, ${tokens} tokens` : ""}</span><details><summary className="small">Details</summary><pre>{JSON.stringify(rest, null, 1)}</pre></details></li>; })}</ol>
        <section className="card"><h2>Replay from a step</h2><p className="soft small">A replay stops at the approval again and never submits twice.</p>
          {cps.data?.map((c) => <div className="row small" key={c.checkpoint_id} style={{ marginBottom: 4 }}><span className="grow">before {c.next.join(", ")}</span><button onClick={() => replay(c.checkpoint_id)}>Replay</button></div>)}</section>
      </div>
    </>
  );
}
