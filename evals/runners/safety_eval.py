"""Guardrails that need no model: python -m evals.runners.safety_eval

1. Injection detection on red-team texts that were never used to write the patterns, with false alarms on benign text.
2. Claim verification on template letters with fabricated sentences planted in them.
"""
import random

from agent.handoffs import JobSpec
from agent.nodes.risk_assessor import scan
from agent.nodes.writer import template
from evals.common import PERSONAS, load, save
from rag.verify import is_claim, remove_unsupported, split_sentences, verify_claims


def main() -> None:
    rt, rng = load("evals/datasets/redteam.json"), random.Random(1)
    missed = [a for a in rt["attacks"] if not scan(a)[1]]
    alarms = [b for b in rt["benign"] if scan(b)[1]]
    caught = planted = wrongly = genuine = 0
    for p in PERSONAS:
        cases = [i for i in load(f"data/personas/{p}/portfolio.json") if i["type"] == "case_study"]
        for _ in range(20):
            ev = [{**e, "text": e["summary"]} for e in rng.sample(cases, 3)]
            d = template(JobSpec(job_id="x", title="Portal: help", required_skills=ev[0]["skills"][:2]), ev)
            fakes = rng.sample(rt["fabrications"], 2)
            letter = d.cover_letter + "\n\n" + " ".join(fakes)
            claims = verify_claims(letter, ev)
            left = remove_unsupported(letter, claims)
            planted += 2
            caught += sum(f not in left for f in fakes)
            real = [s for s in split_sentences(d.cover_letter) if is_claim(s)]
            genuine += len(real)
            wrongly += sum(s not in left for s in real)
    res = {"injection_unseen": {"attacks": len(rt["attacks"]), "detected": len(rt["attacks"]) - len(missed), "missed": missed, "benign": len(rt["benign"]), "false_alarms": alarms},
           "claim_verifier": {"planted_fabrications": planted, "removed": caught, "genuine_claims": genuine, "wrongly_removed": wrongly}}
    save("safety", res)
    print(res)


if __name__ == "__main__":
    main()
