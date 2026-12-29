import pytest

from rag.ingest.loaders import DATA, load_items
from rag.retriever import VARIANTS, Retriever
from rag.verify import remove_unsupported, unsupported_rate, verify_claims

ITEMS = load_items(DATA / "sample" / "portfolio_items.json")


@pytest.mark.parametrize("variant", [v for v in VARIANTS if v != "v8_corrective"])
def test_every_variant_finds_an_exact_tool_name(variant):
    hits = Retriever(ITEMS, variant=variant).search("Celery", k=2)
    assert hits and hits[0]["evidence_id"] == "evidence-002"


def test_tenant_scoping():
    assert Retriever(ITEMS).search("Python", freelancer_id="someone-else") == []


def test_fabricated_claim_is_unsupported_and_removed():
    ev = Retriever(ITEMS).search("churn classification scikit-learn", k=2)
    text = "I built a Kubernetes cluster for a bank. I compared logistic regression and random forest."
    claims = verify_claims(text, ev)
    assert [c.label == "unsupported" for c in claims] == [True, False]
    assert 0 < unsupported_rate(claims) < 1
    assert "Kubernetes" not in remove_unsupported(text, claims)


def test_changed_number_is_unsupported():
    ev = [{"evidence_id": "e", "title": "Portal", "summary": "I delivered a portal and it cut review time by 20%.", "skills": []}]
    assert verify_claims("I delivered a portal and it cut review time by 90%.", ev)[0].label == "unsupported"
    assert verify_claims("I delivered a portal and it cut review time by 20%.", ev)[0].label == "supported"


def test_deleting_the_evidence_removes_the_claim():
    ev = Retriever(ITEMS).search("Celery", k=1)
    claim = "I ran a Celery and Redis worker with nightly pandas feature pipelines."
    assert verify_claims(claim, ev)[0].label == "supported"
    assert verify_claims(claim, [])[0].label == "unsupported"


def test_corrective_variant_returns_nothing_when_evidence_is_weak():
    assert Retriever(ITEMS, variant="v8_corrective").search("underwater welding certificate") == []
