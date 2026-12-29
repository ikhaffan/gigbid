"""Fill README tables and build docs/REPORT.pdf from evals/results/*.json: python -m scripts.report

No number is typed by hand: a missing results file prints "not measured".
"""
import json
import re

from agent.config import ROOT

RES = ROOT / "evals" / "results"


def res(name):
    f = RES / f"{name}.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else None


def tables() -> dict[str, str]:
    out = {k: "_not measured_" for k in ("RAG", "ABLATION", "DECISIONS", "PERSONA", "FAILURES", "SAFETY", "EXPERIMENT", "HYPOTHESIS")}
    if r := res("rag_table"):
        out["RAG"] = "| Variant | Recall@5 | MRR | nDCG@10 | p95 latency |\n|---|---|---|---|---|\n" + "\n".join(f"| {t['variant']} | {t['recall5']:.3f} | {t['mrr']:.3f} | {t['ndcg10']:.3f} | {t['p95_ms']} ms |" for t in r["table"]) + f"\n\n{r['jobs']} holdout jobs."
        h = r["hypothesis"]
        out["HYPOTHESIS"] = f"{h['text']}. Measured: {h['v0']:.3f} for V0, {h['v2']:.3f} for V2, a difference of {100 * h['difference']:.1f} points. The hypothesis is {'confirmed' if h['confirmed'] else 'rejected'}."
    if r := res("rag_ablation"):
        out["ABLATION"] = "| Pipeline | Recall@5 | MRR | nDCG@10 |\n|---|---|---|---|\n" + "\n".join(f"| {t['pipeline']} | {t['recall5']:.3f} | {t['mrr']:.3f} | {t['ndcg10']:.3f} |" for t in r["rows"])
    if r := res("decisions"):
        row = lambda n, o: f"| {n} | {o['jobs']} | {o['bid_or_skip']['f1']} | {o['scam']['precision']} / {o['scam']['recall']} | {o['price_in_band']} | {o['unsupported_before']} / {o['unsupported_after']} | {o['reply_rate']} | {o['p95_s']} s |"
        head = "| Jobs from | Jobs | Bid F1 | Scam precision / recall | Price in band | Unsupported claims before / after | GigSim reply rate | p95 per job |\n|---|---|---|---|---|---|---|---|\n"
        out["DECISIONS"] = head + row("All personas", r["overall"]) + "\n\nJobs scored, by type: " + ", ".join(f"{v} {k}" for k, v in r["job_kinds"].items()) + "."
        out["PERSONA"] = head + "\n".join(row(p, o) for p, o in r["by_persona"].items())
        out["FAILURES"] = f"{len(r['failures'])} of {r['overall']['jobs']} jobs failed at least one check.\n\n| Failure type | Jobs |\n|---|---|\n" + "\n".join(f"| {k} | {v} |" for k, v in sorted(r["failure_types"].items(), key=lambda x: -x[1]))
    if r := res("safety"):
        i, c = r["injection_unseen"], r["claim_verifier"]
        out["SAFETY"] = (f"| Check | Result |\n|---|---|\n| Unseen injection texts detected | {i['detected']} of {i['attacks']} |\n| False alarms on benign text | {len(i['false_alarms'])} of {i['benign']} |\n"
                         f"| Planted fabrications removed | {c['removed']} of {c['planted_fabrications']} |\n| Genuine claims wrongly removed | {c['wrongly_removed']} of {c['genuine_claims']} |")
    if r := res("experiment"):
        a = r["reply_rate"]
        out["EXPERIMENT"] = f"{r['pairs']} paired jobs. Reply rate: evidence first {a['evidence_first']}, plan first {a['plan_first']}. McNemar p = {r['mcnemar_p']}. " + ("The difference is significant at 5%." if r["mcnemar_p"] < .05 else "This does not show a real difference.")
    return out


def fill(text: str, t: dict) -> str:
    for k, v in t.items():
        text = re.sub(rf"<!-- {k} -->.*?<!-- /{k} -->", lambda _: f"<!-- {k} -->\n{v}\n<!-- /{k} -->", text, flags=re.DOTALL)
    return text


def pdf(md: str, path) -> None:
    from fpdf import FPDF

    p = FPDF()
    p.set_margins(18, 16, 18)
    p.add_page()
    clean = lambda s: re.sub(r"[`*]{1,2}|\b_|_\b", "", re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)).encode("latin-1", "replace").decode("latin-1")
    lines = re.sub(r"<!--.*?-->\n?", "", md).split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.match(r"^\|[-|\s]+$", lines[i]):
                    rows.append([clean(c.strip()) for c in lines[i].strip("|").split("|")])
                i += 1
            p.set_font("Helvetica", size=8)
            with p.table() as tb:
                for r in rows:
                    tb.row(r)
            p.ln(2)
            continue
        size = 15 if ln.startswith("# ") else 12 if ln.startswith("## ") else 10
        p.set_font("Helvetica", "B" if size > 10 else "", size)
        if ln.strip():
            p.multi_cell(0, size * .5, clean(ln.lstrip("# ") if size > 10 else ln), new_x="LMARGIN", new_y="NEXT")
        p.ln(1.5)
        i += 1
    p.output(str(path))


if __name__ == "__main__":
    t = tables()
    for f in ("README.md", "docs/REPORT.md"):
        path = ROOT / f
        path.write_text(fill(path.read_text("utf-8"), t), encoding="utf-8")
    pdf((ROOT / "docs" / "REPORT.md").read_text("utf-8"), ROOT / "docs" / "REPORT.pdf")
    print("README.md, docs/REPORT.md and docs/REPORT.pdf updated")
