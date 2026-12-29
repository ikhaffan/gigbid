"""GigSim (student-built stand-in): marketplace state and simulated clients.

The instructor's GigSim was not available, so this one is invented. Clients have HIDDEN preferences
(must-have skill, budget ceiling, dislike of generic openings) and decide with a seeded rule, not an
LLM: the same proposal to the same job always gets the same answer, so runs can be compared.
"""
import json
import math
import re
import sqlite3
import statistics
import threading
import time
from pathlib import Path

SEED = Path(__file__).resolve().parent / "seed"
GENERIC = re.compile(r"(?i)(i am writing to apply|dear (sir|hiring)|motivated|passionate|perfect (fit|candidate))")
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS proposals(id INTEGER PRIMARY KEY, user TEXT, job_id TEXT, status TEXT, payload TEXT, connects INT);
CREATE TABLE IF NOT EXISTS idem(k TEXT PRIMARY KEY, result TEXT);
CREATE TABLE IF NOT EXISTS spend(user TEXT, amount INT);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, user TEXT, conversation_id TEXT, sender TEXT, text TEXT, visible_at REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, user TEXT, proposal_id INT, job_id TEXT, type TEXT, visible_at REAL);
"""


def _load(name):
    return json.loads((SEED / name).read_text(encoding="utf-8"))


class Sim:
    def __init__(self, db: str = ":memory:", delay_s: float = 0.0, connects: int = 400, stream_every_s: float = 0.0):
        self.jobs = {j["job_id"]: j for j in _load("jobs_dev.json") + _load("jobs_live.json")}
        self.live = [j["job_id"] for j in _load("jobs_live.json")]
        self.clients, self.prefs = _load("clients.json"), _load("hidden_prefs.json")
        self.history, self.phrases = _load("history.json"), _load("skill_phrases.json")
        self.delay, self.connects0, self.stream_every = delay_s, connects, stream_every_s
        self.lock = threading.RLock()
        self.db = sqlite3.connect(db, check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT OR IGNORE INTO meta VALUES('t0', ?)", (str(time.time()),))
        self.db.commit()
        self.t0 = float(self._q("SELECT v FROM meta WHERE k='t0'")[0][0])

    def _q(self, sql, args=()):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    # ---- reads
    def search(self, q="", category=None, limit=50, offset=0):
        ids = self.live if not self.stream_every else self.live[: 30 + int((time.time() - self.t0) / self.stream_every)]
        words, out = q.lower().split(), []
        for jid in ids:
            j = self.jobs[jid]
            blob = (j["title"] + " " + j["description"] + " " + " ".join(j["required_skills"])).lower()
            if (not category or j["category"] in (category, "other")) and (not words or any(w in blob for w in words)):
                out.append(j)
        return out[offset: offset + limit]

    def price_stats(self, category, duration_days):
        rows = [h["final_price"] for h in self.history if h["category"] == category and h["duration_days"] == duration_days]
        if len(rows) < 5:
            rows = [h["final_price"] for h in self.history if h["duration_days"] == duration_days] or [300]
        q = statistics.quantiles(rows, n=4) if len(rows) > 1 else [rows[0]] * 3
        return {"category": category, "duration_days": duration_days, "n": len(rows), "p25": q[0], "median": q[1], "p75": q[2]}

    def balance(self, user):
        return self.connects0 - self._q("SELECT COALESCE(SUM(amount),0) FROM spend WHERE user=?", (user,))[0][0]

    # ---- idempotent writes
    def _once(self, user, op, key, fn):
        """Result and side effects commit in one transaction, so a retry can only replay."""
        k = f"{user}:{op}:{key}"
        with self.lock:
            row = self._q("SELECT result FROM idem WHERE k=?", (k,))
            if row:
                return {**json.loads(row[0][0]), "replayed": True}
            try:
                res = fn()
                self.db.execute("INSERT INTO idem VALUES(?,?)", (k, json.dumps(res)))
                self.db.commit()
            except Exception:
                self.db.rollback()
                raise
            return res

    def create_draft(self, user, payload, key):
        job = self.jobs[payload["job_id"]]

        def do():
            cur = self.db.execute("INSERT INTO proposals(user,job_id,status,payload,connects) VALUES(?,?,?,?,?)",
                                  (user, job["job_id"], "draft", json.dumps(payload), job["connects_cost"]))
            return {"proposal_id": cur.lastrowid, "status": "draft", "connects_cost": job["connects_cost"]}
        return self._once(user, "draft", key, do)

    def submit(self, user, proposal_id, key):
        def do():
            row = self._q("SELECT job_id,payload,connects,status FROM proposals WHERE id=? AND user=?", (proposal_id, user))
            if not row:
                raise KeyError(proposal_id)
            job_id, payload, cost, status = row[0]
            if status != "draft":
                raise ValueError("proposal already submitted")
            if self.balance(user) < cost:
                raise ValueError("not enough Connects")
            self.db.execute("INSERT INTO spend VALUES(?,?)", (user, cost))
            self.db.execute("UPDATE proposals SET status='submitted' WHERE id=?", (proposal_id,))
            self._client_decides(user, proposal_id, job_id, json.loads(payload))
            return {"proposal_id": proposal_id, "status": "submitted", "connects_spent": cost}
        return self._once(user, "submit", key, do)

    def send_message(self, user, conversation_id, text, key):
        def do():
            pid = int(conversation_id.split("-")[-1])
            row = self._q("SELECT job_id FROM proposals WHERE id=? AND user=?", (pid, user))
            if not row:
                raise KeyError(conversation_id)
            mid = self._msg(user, conversation_id, "freelancer", text, 0)
            self._client_answers(user, pid, row[0][0], conversation_id)
            return {"message_id": mid, "conversation_id": conversation_id, "status": "sent"}
        return self._once(user, "message", key, do)

    # ---- hidden client behaviour
    def _msg(self, user, conv, sender, text, delay):
        return self.db.execute("INSERT INTO messages(user,conversation_id,sender,text,visible_at) VALUES(?,?,?,?,?)",
                               (user, conv, sender, text, time.time() + delay)).lastrowid

    def _event(self, user, pid, job_id, typ, delay):
        self.db.execute("INSERT INTO events(user,proposal_id,job_id,type,visible_at) VALUES(?,?,?,?,?)", (user, pid, job_id, typ, time.time() + delay))

    def reply_probability(self, job_id, payload):
        """Logistic score over hidden preferences. This IS the simulated market; see docs/DATA_CARD.md."""
        p, job = self.prefs[job_id], self.jobs[job_id]
        letter = payload["cover_letter"]
        text = (letter + " " + " ".join(payload.get("screening_answers", []))).lower()
        first = letter[:200].lower()
        z = 4.0 * (p["responsiveness"] - 0.5) - 1.2
        z += 1.1 if any(t.lower() in text for t in [p["must_have"], *self.phrases[p["must_have"]]]) else -0.5
        z += 0.4 if payload["bid_amount"] <= p["budget_ceiling"] else -1.4
        z -= 1.6 if p["hates_generic"] and GENERIC.search(first) else 0
        z += 0.6 if any(w.lower() in first for w in job["required_skills"] + job["title"].split(":")[:1]) else 0
        z += 0.5 if re.search(r"\d+\s?(%|hours|k\b)", text) else 0
        z += 0.4 if job["screening_questions"] and payload.get("screening_answers") else 0
        z -= 0.7 if len(letter.split()) > 230 else 0
        likes = r"\b(step|first|then|plan)\b" if p["likes"] == "plan" else r"\b(built|delivered|similar|did)\b"
        z += 0.6 if re.search(likes, first) else 0
        return 1 / (1 + math.exp(-z))

    def _client_decides(self, user, pid, job_id, payload):
        luck, prob, d = self.prefs[job_id]["luck"], self.reply_probability(job_id, payload), self.delay
        self._event(user, pid, job_id, "viewed", d)
        if luck[0] >= prob:
            self._event(user, pid, job_id, "lost", d * 3)
            return
        self._event(user, pid, job_id, "replied", d * 2)
        opening = ["Thanks for the proposal. Can you tell me more about your experience with {s}?",
                   "Your price is a bit high for us. Could you do it for ${low}?",
                   "This looks good. When are you free for a short interview call?",
                   "Great, let's continue on Telegram and I will pay you by gift card."][min(3, int(luck[1] * 3.3))]
        text = opening.format(s=self.jobs[job_id]["required_skills"][0], low=round(payload["bid_amount"] * .8))
        self._msg(user, f"conv-{pid}", "client", text, d * 2)

    def _client_answers(self, user, pid, job_id, conv):
        n = self._q("SELECT COUNT(*) FROM messages WHERE user=? AND conversation_id=? AND sender='freelancer'", (user, conv))[0][0]
        luck, d = self.prefs[job_id]["luck"][2], self.delay
        if n == 1:
            self._event(user, pid, job_id, "interview", d)
            self._msg(user, conv, "client", "Thank you, that helps. Could we schedule a call this week?", d)
        elif n == 2:
            hired = luck < 0.6
            self._event(user, pid, job_id, "hired" if hired else "lost", d)
            self._msg(user, conv, "client", "We would like to hire you. Welcome aboard!" if hired else "We went with someone else, thank you.", d)

    def messages(self, user, conv=None, after=0):
        q, args = "SELECT id,conversation_id,sender,text,visible_at FROM messages WHERE user=? AND visible_at<=? AND id>?", [user, time.time(), after]
        if conv:
            q, args = q + " AND conversation_id=?", args + [conv]
        return [dict(zip(("message_id", "conversation_id", "sender", "text", "ts"), r)) for r in self._q(q + " ORDER BY id", args)]

    def events(self, user, after=0):
        rows = self._q("SELECT id,proposal_id,job_id,type,visible_at FROM events WHERE user=? AND visible_at<=? AND id>? ORDER BY id", (user, time.time(), after))
        return [dict(zip(("event_id", "proposal_id", "job_id", "type", "ts"), r)) for r in rows]
