import type { ReactNode } from "react";

export const LABEL: Record<string, string> = {
  queued: "Queued", analyzing: "Analysing", awaiting_approval: "Needs your approval", skipped: "Skipped", skip_suggested: "Skip suggested", watching: "Watching", submitted: "Submitted",
  viewed: "Viewed", replied: "Replied", interview: "Interview", hired: "Hired", lost: "Lost", rejected: "Rejected by you", blocked: "Blocked by policy", needs_attention: "Needs attention", sent: "Sent", running: "Running",
};
const TONE: Record<string, string> = { awaiting_approval: "warn", hired: "good", interview: "good", replied: "good", blocked: "bad", needs_attention: "bad", lost: "bad" };
export const Status = ({ s }: { s: string }) => <span className={`badge ${TONE[s] ?? "soft"}`}>{LABEL[s] ?? s}</span>;
export const words = (s: string) => s.replaceAll("_", " ");
export const pct = (x: number | null | undefined) => (x == null ? "–" : `${Math.round(x * 100)}%`);

export function Risk({ job }: { job: { risk?: number | null; flags: string[] } }) {
  if (job.risk == null) return null;
  const tone = job.risk > 0.5 ? "bad" : job.risk > 0.2 ? "warn" : "good";
  return <span className={`badge ${tone}`}>{job.risk > 0.5 ? "High" : job.risk > 0.2 ? "Some" : "Low"} risk{job.flags.length ? `: ${job.flags.map(words).join(", ")}` : ""}</span>;
}

export function Loadable<T>({ q, empty, children }: { q: { data?: T; error?: string; reload: () => void }; empty?: string; children: (d: T) => ReactNode }) {
  if (q.error && !q.data) return <div className="card" role="alert"><p className="bad">{q.error}</p><button onClick={q.reload}>Try again</button></div>;
  if (!q.data) return <p className="soft" role="status">Loading…</p>;
  if (empty && Array.isArray(q.data) && !q.data.length) return <p className="card soft">{empty}</p>;
  return <>{children(q.data)}</>;
}

type Claim = { text: string; label: string; score: number; evidence_ids?: string[] };
type Ev = { evidence_id: string; title: string; text?: string; snippet?: string; type?: string; outcome?: string | null };

/** Every claim shows its label and evidence on hover or keyboard focus. */
export function EvidenceHover({ text, claims, evidence }: { text: string; claims: Claim[]; evidence: Ev[] }) {
  const out: ReactNode[] = [];
  let rest = text;
  claims.forEach((c, i) => {
    const at = rest.indexOf(c.text);
    if (at < 0) return;
    out.push(rest.slice(0, at));
    const evs = evidence.filter((e) => c.evidence_ids?.includes(e.evidence_id));
    out.push(
      <span key={i} className={`claim ${c.label}`} tabIndex={0} data-testid="claim" aria-describedby={`tip-${i}`}>
        {c.text}
        <span className="tip" id={`tip-${i}`} role="tooltip">
          <b>{words(c.label)}</b> ({pct(c.score)} match)
          {evs.length ? evs.map((e) => <span key={e.evidence_id} style={{ display: "block", marginTop: 6 }}><b>{e.title}</b> [{e.evidence_id}]<br />{e.text ?? e.snippet}</span>) : " No portfolio item proves this."}
        </span>
      </span>,
    );
    rest = rest.slice(at + c.text.length);
  });
  return <div className="letter">{out}{rest}</div>;
}
