import { useState } from "react";
import { Link } from "react-router-dom";
import { ApprovalPanel } from "../components/ApprovalPanel";
import { Loadable, words } from "../components/ui";
import { api, must, useLoad, type S } from "../lib/api";

function Reply({ a, done }: { a: S["Approval"]; done: () => void }) {
  const p = a.payload as any;
  const [text, setText] = useState<string>(p.reply);
  return (
    <>
      <p className="small"><b>{p.intent.kind === "scam" ? <span className="bad">Possible scam</span> : words(p.intent.kind)}</b> <span className="soft">{p.intent.reason}</span></p>
      <label>Suggested reply<textarea style={{ minHeight: "7rem" }} value={text} onChange={(e) => setText(e.target.value)} /></label>
      <ApprovalPanel id={a.id} original={p.reply} text={text} sendLabel="send" done={done} />
    </>
  );
}

export function Messages() {
  const q = useLoad(() => must(api.GET("/api/messages")), [], 3000);
  return (
    <>
      <h1>Messages</h1>
      <Loadable q={q} empty="No client messages yet. They appear here when a client answers a proposal.">
        {(threads) => threads.map((t) => (
          <section className="card" key={t.conversation_id} data-testid="thread">
            <h2>{t.job_row ? <Link to={`/jobs/${t.job_row}`}>{t.job_title}</Link> : t.conversation_id}</h2>
            {t.messages.map((m) => <div key={m.message_id} className={`msg ${m.sender}`}><div className="soft small">{m.sender === "client" ? "Client" : "You"}</div>{m.text}</div>)}
            {t.approval && <Reply key={t.approval.id} a={t.approval} done={q.reload} />}
          </section>
        ))}
      </Loadable>
    </>
  );
}
