"""C2 long-term memory: only promoted knowledge is stored, by an explicit rule. Raw tool output never is.

Style rule: the same edit label must appear in at least `min_edits` of the user's edits AND in at least
`min_consistency` of the last ten. Outcome memory holds counts per job category, never text.
"""
import re
from collections import Counter

from agent.config import load_config

STYLE_NS = ("style_memory",)
OUTCOME_NS = ("outcome_memory",)
WATCHED = {"passionate", "motivated", "excited", "leverage", "utilize", "expert", "simply", "just", "very"}


def label_edit(original: str, edited: str) -> list[str]:
    """Turn a diff into normalised labels. Only labels are kept, so memory never stores the user's text."""
    labels = []
    first = re.split(r"(?<=[.!?])\s+", original.strip(), maxsplit=1)
    if len(first) == 2 and first[0] not in edited and first[1][:60] in edited:
        labels.append("cut_first_sentence")
    before, after = set(re.findall(r"[a-z]+", original.lower())), set(re.findall(r"[a-z]+", edited.lower()))
    labels += [f"ban:{w}" for w in sorted((before - after) & WATCHED)]
    if len(edited.split()) < 0.7 * len(original.split()):
        labels.append("shorter")
    return labels


def should_promote_style_edit(edit_count: int, consistent_pattern: bool) -> bool:
    return edit_count >= load_config()["memory"]["min_edits"] and consistent_pattern


async def promote_style(store, user_id: str, edits: list[list[str]]) -> list[str]:
    """edits: one label list per edited draft, oldest first. Returns the rules now in memory because of them."""
    recent, promoted = edits[-10:], []
    for label, n in Counter(x for e in recent for x in set(e)).items():
        if should_promote_style_edit(n, n / len(recent) >= load_config()["memory"]["min_consistency"]):
            await store.aput(STYLE_NS + (user_id,), label, {"rule": label, "support": n, "edits_seen": len(recent)})
            promoted.append(label)
    return promoted


async def promote_outcome(store, user_id: str, category: str, event: str) -> None:
    """Runs only on terminal or reply events that came from the marketplace."""
    field = {"submitted": "bids", "replied": "replies", "hired": "wins"}.get(event)
    if not field:
        return
    cur = await store.aget(OUTCOME_NS + (user_id,), category)
    v = {"category": category, "bids": 0, "replies": 0, "wins": 0, **(cur.value if cur else {})}
    v[field] += 1
    await store.aput(OUTCOME_NS + (user_id,), category, v)
