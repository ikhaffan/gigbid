import { Link } from "react-router-dom";
import { LABEL, Loadable } from "../components/ui";
import { api, must, useLoad } from "../lib/api";

const COLUMNS = ["awaiting_approval", "submitted", "viewed", "replied", "interview", "hired", "lost"];

export function Pipeline() {
  const q = useLoad(() => must(api.GET("/api/jobs")), [], 3000);
  return (
    <>
      <h1>Pipeline</h1>
      <Loadable q={q}>
        {(jobs) => (
          <div className="board">
            {COLUMNS.map((c) => {
              const mine = jobs.filter((j) => j.status === c);
              return <section key={c} aria-label={LABEL[c]}><h2>{c === "awaiting_approval" ? "Drafted" : LABEL[c]} <span className="soft">{mine.length}</span></h2>
                {mine.map((j) => <Link key={j.id} to={c === "awaiting_approval" ? `/studio/${j.id}` : `/jobs/${j.id}`}>{j.title}<div className="soft small">${j.price} · {j.connects} Connects</div></Link>)}</section>;
            })}
          </div>
        )}
      </Loadable>
    </>
  );
}
