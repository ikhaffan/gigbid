import { useState, type FormEvent } from "react";
import { api, must, setToken, type S } from "../lib/api";

export function SignIn({ done }: { done: () => void }) {
  const [isNew, setNew] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = { email: String(f.get("email")), password: String(f.get("password")) };
    try {
      setToken((await must(isNew ? api.POST("/api/auth/register", { body }) : api.POST("/api/auth/login", { body }))).token);
      done();
    } catch (x) { setError((x as Error).message); }
  }
  return (
    <form className="signin" onSubmit={submit}>
      <h1>GigBid</h1>
      <p className="soft">Finds freelance jobs, checks them and drafts proposals from your real work. You approve everything before it is sent.</p>
      <label>Email<input name="email" type="email" required autoComplete="email" /></label>
      <label>Password<input name="password" type="password" required minLength={8} autoComplete={isNew ? "new-password" : "current-password"} /></label>
      {error && <p className="bad" role="alert">{error}</p>}
      <div className="row"><button className="primary">{isNew ? "Create account" : "Sign in"}</button><button type="button" onClick={() => setNew(!isNew)}>{isNew ? "I have an account" : "Create an account"}</button></div>
    </form>
  );
}

const PERSONAS = [["ai_engineer", "Alex Morgan, AI/ML engineer (sample)", 45, 300, "ai"], ["web_developer", "Sam Rivera, web developer (sample)", 40, 250, "web"], ["data_analyst", "Noor Haddad, data analyst (sample)", 35, 200, "data"], ["own", "My own profile", 30, 100, "web"]] as const;

export function Onboarding({ done }: { done: () => void }) {
  const [p, setP] = useState<(typeof PERSONAS)[number]>(PERSONAS[0]);
  const [error, setError] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    try {
      await must(api.POST("/api/auth/onboard", { body: {
        persona: p[0], display_name: (f.get("name") as string) || null, skills: String(f.get("skills") ?? "").split(",").map((s) => s.trim()).filter(Boolean),
        settings: { hourly_rate: Number(f.get("rate")), minimum_budget: Number(f.get("floor")), weekly_connects: Number(f.get("connects")), autonomy: "auto_skip", experiment: false,
          searches: [{ query: "", category: f.get("category") as S["Search"]["category"] }] },
      } }));
      done();
    } catch (x) { setError((x as Error).message); }
  }
  return (
    <form className="signin" onSubmit={submit}>
      <h1>Set up your profile</h1>
      <fieldset className="card"><legend>Portfolio</legend>{PERSONAS.map((x) => <label key={x[0]}><input type="radio" name="persona" checked={p[0] === x[0]} onChange={() => setP(x)} /> {x[1]}</label>)}</fieldset>
      {p[0] === "own" && <><label>Name<input name="name" required /></label><label>Skills, separated by commas<input name="skills" required placeholder="React, PostgreSQL" /></label><p className="soft small">Upload case studies and your CV in Settings after this step.</p></>}
      <div key={p[0]}>
        <label>Hourly rate (USD)<input name="rate" type="number" min={1} defaultValue={p[2]} required /></label>
        <label>Smallest project you accept (USD)<input name="floor" type="number" min={0} defaultValue={p[3]} required /></label>
        <label>Connects budget per week<input name="connects" type="number" min={0} defaultValue={80} required /></label>
        <label>Job category to search<select name="category" defaultValue={p[4]}><option value="ai">AI and ML</option><option value="web">Web</option><option value="data">Data</option></select></label>
      </div>
      {error && <p className="bad" role="alert">{error}</p>}
      <button className="primary">Start finding jobs</button>
    </form>
  );
}
