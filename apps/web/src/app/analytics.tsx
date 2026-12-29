import { Loadable, words } from "../components/ui";
import { api, must, useLoad, type S } from "../lib/api";

const rate = (a: number, n: number) => (n ? `${Math.round((100 * a) / n)}%` : "–");
const Group = ({ title, rows }: { title: string; rows: S["CategoryStats"][] }) => (
  <section className="card scroll"><h2>{title}</h2>
    {rows.length ? <table><thead><tr><th>Group</th><th>Proposals</th><th>Reply rate</th><th>Hire rate</th><th>Connects</th></tr></thead>
      <tbody>{rows.map((r) => <tr key={r.category}><td>{words(r.category)}</td><td>{r.bids}</td><td>{rate(r.replies, r.bids)}</td><td>{rate(r.hires, r.bids)}</td><td>{r.connects}</td></tr>)}</tbody></table> : <p className="soft">No proposals submitted yet.</p>}
  </section>
);

export function Analytics() {
  const q = useLoad(() => must(api.GET("/api/analytics")), [], 5000);
  return (
    <>
      <h1>Analytics</h1>
      <Loadable q={q}>
        {(a) => (
          <>
            <div className="stats">{([["Proposals sent", a.proposals], ["Connects spent", a.connects_spent], ["Time per job, median", `${(a.p50_ms / 1000).toFixed(1)} s`], ["Time per job, p95", `${(a.p95_ms / 1000).toFixed(1)} s`], ["Cost per proposal", `$${a.cost_per_proposal.toFixed(4)}`]] as const).map(([k, v]) => <div className="card stat" key={k}><b>{v}</b>{k}</div>)}</div>
            <Group title="By category" rows={a.by_category} />
            <Group title="By writing strategy" rows={a.by_strategy} />
            <section className="card"><h2>Why you rejected drafts</h2>{a.rejection_reasons.length ? <ul>{a.rejection_reasons.map(([r, n]) => <li key={String(r)}>{r} ({n})</li>)}</ul> : <p className="soft">No rejections yet.</p>}</section>
          </>
        )}
      </Loadable>
    </>
  );
}
