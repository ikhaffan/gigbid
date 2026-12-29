import { createRoot } from "react-dom/client";
import { BrowserRouter, NavLink, Navigate, Route, Routes } from "react-router-dom";
import { Analytics } from "./app/analytics";
import { Inbox } from "./app/inbox";
import { JobDetail } from "./app/job";
import { Messages } from "./app/messages";
import { Pipeline } from "./app/pipeline";
import { Run, Runs } from "./app/runs";
import { Settings } from "./app/settings";
import { Onboarding, SignIn } from "./app/signin";
import { Studio } from "./app/studio";
import { api, must, setToken, token, useLoad } from "./lib/api";
import "./style.css";

function Banner() {
  const { data } = useLoad(() => must(api.GET("/api/marketplace/health")), [], 5000);
  if (!data || data.marketplace_up) return null;
  return <div className="banner" role="alert"><b>Marketplace unavailable.</b> {data.queued ? `${data.queued} task(s) are queued.` : "New work will be queued."} Your approvals are saved, and GigBid continues by itself when the connection returns.</div>;
}

function App() {
  const me = useLoad(() => (token() ? must(api.GET("/api/auth/me")) : Promise.resolve(null)));
  if (me.error) return <div className="signin"><p role="alert" className="bad">{me.error}</p><button onClick={me.reload}>Try again</button></div>;
  if (me.data === undefined) return <p className="signin soft" role="status">Loading…</p>;
  if (!me.data) return <SignIn done={me.reload} />;
  if (!me.data.onboarded) return <Onboarding done={me.reload} />;
  const links = [["/", "Inbox"], ["/pipeline", "Pipeline"], ["/messages", "Messages"], ["/runs", "Agent runs"], ["/analytics", "Analytics"], ["/settings", "Settings"]];
  return (
    <div className="shell">
      <nav aria-label="Main">
        <strong>GigBid</strong>
        {links.map(([to, name]) => <NavLink key={to} to={to} end={to === "/"}>{name}</NavLink>)}
        <button onClick={() => { setToken(null); location.assign("/"); }}>Sign out</button>
      </nav>
      <main>
        <Banner />
        <Routes>
          <Route path="/" element={<Inbox />} />
          <Route path="/jobs/:id" element={<JobDetail />} />
          <Route path="/studio/:id" element={<Studio />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="/messages" element={<Messages />} />
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/:id" element={<Run />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/settings" element={<Settings me={me.data} saved={me.reload} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<BrowserRouter><App /></BrowserRouter>);
