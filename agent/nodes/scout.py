"""Scout: run a saved search through the marketplace port and drop reposts."""
import hashlib
import re


def fingerprint(job: dict) -> str:
    """Same client + same normalised title and text = the same job, whatever its id."""
    text = re.sub(r"\W+", " ", f"{job.get('client_id')} {job['title']} {job['description']}".lower()).strip()
    return hashlib.sha1(text.encode()).hexdigest()


async def scout(marketplace, searches: list[dict], known: set[str]) -> list[dict]:
    """`known` holds fingerprints already seen for this user. Returns only new jobs."""
    fresh = []
    for s in searches:
        for job in await marketplace.search_jobs(s.get("query", ""), s.get("category"), s.get("limit", 50)):
            fp = fingerprint(job)
            if fp not in known:
                known.add(fp)
                fresh.append({**job, "_fingerprint": fp})
    return fresh
