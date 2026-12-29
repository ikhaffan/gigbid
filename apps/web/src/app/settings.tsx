import { useState, type FormEvent } from "react";
import { Loadable, words } from "../components/ui";
import { api, must, token, useLoad, type S } from "../lib/api";

const RULE: Record<string, string> = { cut_first_sentence: "Always cut the first sentence", shorter: "Keep drafts shorter" };

export function Settings({ me, saved }: { me: S["Me"]; saved: () => void }) {
  const s = me.settings!;
  const [note, setNote] = useState("");
  const [searches, setSearches] = useState(s.searches);
  const mem = useLoad(() => must(api.GET("/api/memory")));
  const items = useLoad(() => must(api.GET("/api/portfolio")));
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await must(api.PUT("/api/settings", { body: { hourly_rate: Number(f.get("rate")), minimum_budget: Number(f.get("floor")), weekly_connects: Number(f.get("connects")), autonomy: f.get("autonomy") as "ask_all", experiment: f.get("experiment") === "on", searches } }));
      setNote("Saved."); saved();
    } catch (x) { setNote((x as Error).message); }
  }
  async function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const r = await fetch("/api/portfolio", { method: "POST", headers: { Authorization: `Bearer ${token()}` }, body: new FormData(form) });
    setNote(r.ok ? "Added. The next analysis can use it." : (await r.json()).detail ?? "Upload failed");
    if (r.ok) form.reset();
    items.reload();
  }
  const change = (i: number, v: Partial<S["Search"]>) => setSearches(searches.map((x, k) => (k === i ? { ...x, ...v } : x)));
  return (
    <>
      <h1>Settings</h1>
      {note && <p className="card" role="status">{note}</p>}
      <div className="two">
        <form className="card" onSubmit={save}>
          <h2>Bidding</h2>
          <label>Hourly rate (USD)<input name="rate" type="number" min={1} defaultValue={s.hourly_rate} /></label>
          <label>Smallest project (USD)<input name="floor" type="number" min={0} defaultValue={s.minimum_budget} /></label>
          <label>Connects budget per week<input name="connects" type="number" min={0} defaultValue={s.weekly_connects} /></label>
          <label>Autonomy<select name="autonomy" defaultValue={s.autonomy}><option value="auto_skip">Skip weak jobs for me</option><option value="ask_all">Ask me about every job</option></select></label>
          <p className="soft small">GigBid never submits or sends anything without your approval, whichever you choose.</p>
          <label><input name="experiment" type="checkbox" defaultChecked={s.experiment} /> Test two writing strategies against each other</label>
          <h2>Saved searches</h2>
          {searches.map((x, i) => <div className="row" key={i} style={{ marginBottom: 6 }}><input aria-label="Keywords" className="grow" placeholder="Any keywords" value={x.query} onChange={(e) => change(i, { query: e.target.value })} /><select aria-label="Category" style={{ width: 90 }} value={x.category ?? ""} onChange={(e) => change(i, { category: (e.target.value || null) as S["Search"]["category"] })}><option value="">All</option><option value="ai">AI</option><option value="web">Web</option><option value="data">Data</option></select><button type="button" onClick={() => setSearches(searches.filter((_, k) => k !== i))}>Remove</button></div>)}
          <div className="row"><button type="button" onClick={() => setSearches([...searches, { query: "", category: null }])}>Add search</button><button className="primary">Save</button></div>
        </form>
        <div>
          <section className="card"><h2>What GigBid has learned</h2>
            <Loadable q={mem} empty="Nothing yet. A style rule is saved after you make the same edit three times.">{(m) => m.map((x) => <div className="row" key={x.namespace + x.key} style={{ marginBottom: 6 }}><span className="grow">{x.namespace === "style_memory" ? <>{RULE[x.key] ?? `Never say "${x.key.replace("ban:", "")}"`} <span className="soft small">from {String(x.value.support)} edits</span></> : <>{x.key}: {String(x.value.bids)} bids, {String(x.value.replies)} replies, {String(x.value.wins)} wins</>}</span><button onClick={async () => { await api.DELETE("/api/memory/{namespace}/{key}", { params: { path: { namespace: x.namespace, key: x.key } } }); mem.reload(); }}>Forget</button></div>)}</Loadable></section>
          <section className="card"><h2>Connected account</h2><p>Marketplace: <b>{me.marketplace_mode === "gigsim" ? "GigSim simulator" : words(me.marketplace_mode)}</b></p><p>Model profile: <b>{me.model_profile}</b></p></section>
          <form className="card" onSubmit={upload}><h2>Add portfolio work</h2>
            <label>File (PDF, Markdown or text)<input name="file" type="file" accept=".pdf,.md,.txt" required /></label>
            <label>Type<select name="type"><option value="case_study">Case study</option><option value="cv">CV</option><option value="repo_readme">Repository README</option><option value="review">Client review</option></select></label>
            <label>Skills it proves, separated by commas<input name="skills" /></label><button className="primary">Add</button></form>
          <section className="card"><h2>Portfolio</h2><Loadable q={items} empty="Empty. Add a case study first, because proposals use only this evidence.">{(p) => <div style={{ maxHeight: 320, overflowY: "auto" }}>{p.map((x) => <div className="row small" key={x.evidence_id} style={{ marginBottom: 5 }}><span className="grow">{x.title} <span className="soft">{words(x.type)}</span></span><button onClick={async () => { await api.DELETE("/api/portfolio/{evidence_id}", { params: { path: { evidence_id: x.evidence_id } } }); items.reload(); }}>Delete</button></div>)}</div>}</Loadable></section>
        </div>
      </div>
    </>
  );
}
