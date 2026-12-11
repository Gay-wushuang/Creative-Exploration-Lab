"""CEL-502a: live public research sidecar; deliberately not a strict AI runner.

No ChatGPT cookies, browser automation, private endpoints or model API.
The trusted host owns this SQLite database and the provider configuration.
Provider injection is for trusted tests; test receipts never equal live receipts.
"""
import argparse
import hashlib
import importlib.util
import json
import random
import secrets
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .core import canonical, digest, require, GateError

API = "https://en.wikipedia.org/w/api.php"
MAX_BYTES = 1024 * 1024
SAMPLE_COUNT = 12

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("redirect refused")

class Wikimedia:
    """Fixed public HTTPS endpoint; no caller-controlled URLs or credentials."""
    def __init__(self, contact):
        require(isinstance(contact, str) and contact.strip() and len(contact) <= 200
                and "\n" not in contact and "\r" not in contact, "contact required")
        self.agent = "CreativeExplorationLab/5.0-alpha (contact: " + contact + ")"
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def get(self, params):
        url = API + "?" + urlencode({"action": "query", "format": "json",
                                    "formatversion": 2, **params})
        req = Request(url, headers={"User-Agent": self.agent, "Accept": "application/json"})
        with self.opener.open(req, timeout=12) as response:
            require(response.status == 200, "HTTP failure")
            raw = response.read(MAX_BYTES + 1)
        require(len(raw) <= MAX_BYTES, "response too large")
        data = json.loads(raw)
        require(isinstance(data, dict) and "error" not in data, "provider error")
        return {"url": url, "sha256": hashlib.sha256(raw).hexdigest(),
                "raw": raw.decode("utf-8"), "fetched_at": time.time()}

def parse_response(response):
    require(hashlib.sha256(response["raw"].encode("utf-8")).hexdigest() ==
            response["sha256"], "response integrity failure")
    data = json.loads(response["raw"])
    require(isinstance(data, dict) and "error" not in data and
            isinstance(data.get("query"), dict), "invalid provider response")
    return data["query"]

def rows_from(response, key):
    rows = parse_response(response).get(key)
    require(isinstance(rows, list), "missing catalog")
    seen, out = set(), []
    for item in rows:
        page = item.get("id" if key == "random" else "pageid")
        title = item.get("title")
        if type(page) is int and page > 0 and isinstance(title, str) and title.strip() and page not in seen:
            seen.add(page)
            out.append({"title": title, "source": "English Wikipedia",
                        "url": "https://en.wikipedia.org/?curid=" + str(page),
                        "page_id": page})
    require(bool(out), "empty catalog")
    return out

def extract_from(response, page_id):
    pages = parse_response(response).get("pages", [])
    require(len(pages) == 1 and pages[0].get("pageid") == page_id, "page mismatch")
    p = pages[0]
    require("missing" not in p and isinstance(p.get("extract"), str) and
            len(p["extract"].strip()) >= 100, "insufficient article extract")
    return {"page_id": page_id, "title": p["title"], "text": p["extract"],
            "url": "https://en.wikipedia.org/?curid=" + str(page_id),
            "evidence_type": "article_intro_extract", "license": "CC BY-SA; see article history"}

def sample(rows, seed):
    # Use the existing CEL sampler, not a model-authored random choice.
    script = Path(__file__).resolve().parents[1] / "skills/anime-cover-art-director/scripts/sample_stimuli.py"
    spec = importlib.util.spec_from_file_location("cel_sampler", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.sample(rows, 1, seed)

class ResearchStore:
    profile = "single-v1"
    def __init__(self, db, contact=None, *, test_provider=None):
        self.db = str(db)
        self.provider = test_provider if test_provider is not None else Wikimedia(contact)
        self.environment = "fixture" if test_provider is not None else "live_public"
        with self.tx() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS research_sessions (
                id TEXT PRIMARY KEY, environment TEXT NOT NULL, state TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS research_events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL,
                environment TEXT NOT NULL, op TEXT NOT NULL, outcome TEXT NOT NULL,
                body TEXT NOT NULL, sha256 TEXT NOT NULL, created REAL NOT NULL,
                FOREIGN KEY(session_id) REFERENCES research_sessions(id))""")

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.db, timeout=45, isolation_level=None)
        c.execute("PRAGMA foreign_keys=ON")
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def _state(self, c, sid):
        row = c.execute("SELECT environment,state FROM research_sessions WHERE id=?", (sid,)).fetchone()
        require(row is not None and row[0] == self.environment, "session environment mismatch")
        state = json.loads(row[1])
        require(state.get("profile", "single-v1") == self.profile, "session profile mismatch")
        return state

    def _save(self, c, sid, state):
        c.execute("UPDATE research_sessions SET state=? WHERE id=?", (canonical(state), sid))

    def _event(self, c, sid, op, outcome, body):
        cur = c.execute("INSERT INTO research_events(session_id,environment,op,outcome,body,sha256,created) VALUES(?,?,?,?,?,?,?)",
                        (sid, self.environment, op, outcome, canonical(body), digest(body), time.time()))
        return cur.lastrowid

    def _verified_event(self, c, sid, seq, op):
        row = c.execute("SELECT session_id,environment,op,outcome,body,sha256 FROM research_events WHERE seq=?", (seq,)).fetchone()
        require(row is not None and row[:4] == (sid, self.environment, op, "ok"), "event scope mismatch")
        body = json.loads(row[4])
        require(digest(body) == row[5], "event integrity mismatch")
        return body

    def start(self, approved_public_query):
        """Host approves the public search phrase; never forward the original brief or images."""
        require(isinstance(approved_public_query, str) and 0 < len(approved_public_query.strip()) <= 200,
                "approved public query required")
        sid = uuid.uuid4().hex
        state = {"profile": self.profile, "query": approved_public_query.strip(), "seed": secrets.randbits(64),
                 "knowledge_catalog": None, "knowledge_extract": None,
                 "random_catalog": None, "random_draw": None, "random_extract": None}
        with self.tx() as c:
            c.execute("INSERT INTO research_sessions VALUES(?,?,?)",
                      (sid, self.environment, canonical(state)))
        return sid

    def _step(self, sid, key, build):
        # Serialize state updates; only trusted fixed adapter code can create successful receipts.
        # Requests are bounded; no automatic retries or redraws. Errors are persisted separately.
        try:
            with self.tx() as c:
                s = self._state(c, sid)
                if s[key] is not None:
                    return self._verified_event(c, sid, s[key], key)
                body = build(c, s)
                s[key] = self._event(c, sid, key, "ok", body)
                self._save(c, sid, s)
                return body
        except Exception as exc:
            with self.tx() as c:
                self._state(c, sid)
                self._event(c, sid, key, "failed", {"error_type": type(exc).__name__})
            raise

    def knowledge(self, sid):
        def catalog(c, s):
            response = self.provider.get({"list": "search", "srsearch": s["query"],
                                          "srnamespace": 0, "srlimit": 5})
            return {"response": response, "rows": rows_from(response, "search")}
        self._step(sid, "knowledge_catalog", catalog)
        def article(c, s):
            cat = self._verified_event(c, sid, s["knowledge_catalog"], "knowledge_catalog")
            return self._read(cat["rows"][0]["page_id"])
        return self._step(sid, "knowledge_extract", article)

    def serendipity(self, sid):
        def catalog(c, s):
            # No brief, query, candidate, asset, or user data enters random provider request.
            response = self.provider.get({"list": "random", "rnnamespace": 0,
                                          "rnlimit": SAMPLE_COUNT, "rnfilterredir": "nonredirects",
                                          "rnminsize": 1000})
            rows = rows_from(response, "random")
            require(len(rows) >= 2, "insufficient random pool")
            return {"response": response, "rows": rows, "freshness": "unknown",
                    "scope": "one provider batch, not the entire knowledge universe"}
        self._step(sid, "random_catalog", catalog)
        def draw(c, s):
            cat = self._verified_event(c, sid, s["random_catalog"], "random_catalog")
            return sample(cat["rows"], s["seed"])
        self._step(sid, "random_draw", draw)
        def article(c, s):
            selected = self._verified_event(c, sid, s["random_draw"], "random_draw")
            return self._read(selected["sample"][0]["item"]["page_id"])
        return self._step(sid, "random_extract", article)

    def _read(self, page):
        response = self.provider.get({"prop": "extracts", "pageids": page,
                                      "exintro": 1, "explaintext": 1, "exchars": 1200})
        try:
            return {"response": response, "article": extract_from(response, page)}
        except GateError as exc:
            if str(exc) != "insufficient article extract":
                raise
            # Keep the same selected page. Try a longer article extract, not a redraw.
            intro = response
            response = self.provider.get({"prop": "extracts", "pageids": page,
                                          "explaintext": 1, "exchars": 1200})
            article = extract_from(response, page)
            article["evidence_type"] = "article_body_extract"
            return {"response": response, "article": article, "intro_response": intro}

    def report(self, sid):
        with self.tx() as c:
            s = self._state(c, sid)
            events = {}
            for key in ("knowledge_catalog", "knowledge_extract", "random_catalog", "random_draw", "random_extract"):
                if s[key] is not None:
                    events[key] = self._verified_event(c, sid, s[key], key)
            failures = c.execute("SELECT op,body FROM research_events WHERE session_id=? AND outcome='failed' ORDER BY seq", (sid,)).fetchall()
            return {"session": sid, "environment": self.environment,
                    "status": "partial", "strict_exploration_pass": False,
                    "seed": s["seed"], "events": events,
                    "failures": [{"op": op, **json.loads(body)} for op, body in failures],
                    "limitations": ["single provider; introductory extracts only",
                                    "not independent model calls or full multi-source CEL sampler",
                                    "no creative reasoning, experiment or production authorization"]}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True)
    p.add_argument("--contact", required=True, help="public contact for Wikimedia User-Agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    start = sub.add_parser("start")
    start.add_argument("public_query", help="explicitly approved public keywords; no personal data")
    for name in ("knowledge", "serendipity", "report"):
        cmd = sub.add_parser(name)
        cmd.add_argument("session")
    a = p.parse_args()
    r = ResearchStore(a.db, a.contact)
    if a.cmd == "start":
        print(r.start(a.public_query))
    else:
        print(json.dumps(getattr(r, a.cmd)(a.session), ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
