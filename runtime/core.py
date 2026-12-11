"""CEL-501: trusted-host, mock-only workflow prototype (stdlib, SQLite).

Only the host may instantiate Runtime or access its database. A model gets
ModelPort, never the Runtime object, filesystem, or arbitrary Python execution.
This is not an MCP server, security sandbox, or real research/production engine.
"""
import hashlib
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager

VERSION = "5.0.0-alpha.1"
PATHS = ("knowledge_discovery", "serendipity", "transformation")
EXPLORE = ("design_only", "select_then_produce")
DIRECT = ("direct_produce", "implementation_only", "revision_only")
MODES = EXPLORE + DIRECT + ("discussion_only", "qa_only")
OPS = ("image_generate", "image_edit", "layout", "assemble", "other")

class GateError(ValueError):
    pass

def require(condition, reason):
    if not condition:
        raise GateError(reason)

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)

def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()

def clean_contract(value):
    require(isinstance(value, dict), "contract must be an object")
    require(all(isinstance(value.get(k), str) and value[k].strip()
                for k in ("core", "scope", "visible_evidence")), "incomplete contract")
    require(value.get("operation") in OPS, "unknown operation")
    return json.loads(canonical(value))

class Runtime:
    def __init__(self, db):
        self.db = str(db)
        with self._tx() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS cel_runs (
                id TEXT PRIMARY KEY, state TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS cel_receipts (
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL, operation TEXT NOT NULL,
                input TEXT NOT NULL, output TEXT NOT NULL, input_hash TEXT NOT NULL,
                output_hash TEXT NOT NULL, environment TEXT NOT NULL CHECK(environment='mock'),
                FOREIGN KEY(run_id) REFERENCES cel_runs(id))""")
            c.execute("""CREATE TABLE IF NOT EXISTS cel_user_events (
                event_id TEXT PRIMARY KEY, run_id TEXT NOT NULL,
                contract_hash TEXT NOT NULL, operation TEXT NOT NULL,
                created REAL NOT NULL, FOREIGN KEY(run_id) REFERENCES cel_runs(id))""")

    @contextmanager
    def _tx(self):
        c = sqlite3.connect(self.db, timeout=15, isolation_level=None)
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

    def _load(self, c, run):
        row = c.execute("SELECT state FROM cel_runs WHERE id=?", (run,)).fetchone()
        require(row is not None, "unknown run")
        return json.loads(row[0])

    def _save(self, c, run, state):
        c.execute("UPDATE cel_runs SET state=? WHERE id=?", (canonical(state), run))

    def _receipt(self, c, run, op, data, result):
        # Only invoked by trusted, fixed mock adapters after they return.
        rid = uuid.uuid4().hex
        c.execute("INSERT INTO cel_receipts VALUES(?,?,?,?,?,?,?,?)",
                  (rid, run, op, canonical(data), canonical(result),
                   digest(data), digest(result), "mock"))
        return rid

    def _verify(self, c, run, rid, op, expected_input=None):
        row = c.execute("""SELECT run_id,operation,input,output,input_hash,output_hash,environment
                           FROM cel_receipts WHERE id=?""", (rid,)).fetchone()
        require(row is not None, "missing receipt")
        owner, operation, inp, out, ih, oh, env = row
        require(owner == run and operation == op and env == "mock", "receipt scope mismatch")
        data, result = json.loads(inp), json.loads(out)
        require(digest(data) == ih and digest(result) == oh, "receipt integrity failure")
        if expected_input is not None:
            require(digest(expected_input) == ih, "receipt input mismatch")
        return result

    def start(self, mode, brief, *, contract=None, layout_only=False):
        """Trusted user/host entry. No model-controlled mode escalation."""
        require(mode in MODES, "unknown mode")
        require(isinstance(brief, str) and brief.strip(), "brief required")
        require(type(layout_only) is bool, "invalid layout flag")
        require((contract is not None) == (mode in DIRECT), "direct route needs contract")
        if contract is not None:
            contract = clean_contract(contract)
            require(not layout_only or contract["operation"] == "layout", "layout only")
        run = uuid.uuid4().hex
        state = dict(mode=mode, brief=brief, layout_only=layout_only, environment="mock",
                     stage="research" if mode in EXPLORE else
                     ("selected" if mode in DIRECT else "nonproduction"),
                     research={}, experiment=None, candidates={}, review=None,
                     selected="direct" if contract else None, contract=contract,
                     authorization=None, production=None, qa=None)
        with self._tx() as c:
            c.execute("INSERT INTO cel_runs VALUES(?,?)", (run, canonical(state)))
        return run

    def status(self, run):
        with self._tx() as c:
            return self._load(c, run)

    def model_port(self, run):
        self.status(run)
        return ModelPort(self, run)

    def research(self, run, path):
        require(path in PATHS, "unknown path")
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "research", "invalid research stage")
            data = {"brief": s["brief"], "path": path}
            if path in s["research"]:
                self._verify(c, run, s["research"][path], path, data)
                return s["research"][path]
            # Deterministic MOCK tool execution, not actual search or sampling.
            result = {"mock": True, "path": path, "fixture": digest(data)}
            rid = self._receipt(c, run, path, data, result)
            s["research"][path] = rid
            self._save(c, run, s)
            return rid

    def _research_ready(self, c, run, s):
        for path in PATHS:
            require(path in s["research"], "research missing: " + path)
            self._verify(c, run, s["research"][path], path, {"brief": s["brief"], "path": path})

    def experiment(self, run):
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "research", "invalid experiment stage")
            self._research_ready(c, run, s)
            data = dict(s["research"])
            if not s["experiment"]:
                s["experiment"] = self._receipt(c, run, "experiment", data,
                                               {"mock": True, "fixture": digest(data)})
                self._save(c, run, s)
            self._verify(c, run, s["experiment"], "experiment", data)
            return s["experiment"]

    def _exploration_ready(self, c, run, s):
        self._research_ready(c, run, s)
        self._verify(c, run, s["experiment"], "experiment", s["research"])

    def submit_candidates(self, run, candidates):
        require(isinstance(candidates, dict) and set(candidates) == {"A", "B", "C"},
                "three candidates required")
        candidates = {k: clean_contract(v) for k, v in candidates.items()}
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "research", "invalid candidate stage")
            self._exploration_ready(c, run, s)
            require(not s["layout_only"] or all(v["operation"] == "layout"
                    for v in candidates.values()), "layout only")
            s.update(stage="review", candidates=candidates)
            self._save(c, run, s)

    def review(self, run):
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "review", "invalid review stage")
            self._exploration_ready(c, run, s)
            data = s["candidates"]
            if not s["review"]:
                s["review"] = self._receipt(c, run, "review", data, {"mock": True, "pass": True})
                self._save(c, run, s)
            return s["review"]

    def publish(self, run):
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "review", "invalid publication stage")
            self._exploration_ready(c, run, s)
            require(self._verify(c, run, s["review"], "review", s["candidates"])["pass"],
                    "review failed")
            s["stage"] = "awaiting_selection"
            self._save(c, run, s)
            return s["candidates"]

    def select(self, run, candidate):
        """Trusted host user event, separate from explicit production authorization."""
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "awaiting_selection", "invalid selection stage")
            require(candidate in s["candidates"], "unknown candidate")
            s.update(stage="selected", selected=candidate, contract=s["candidates"][candidate])
            self._save(c, run, s)
            return digest(s["contract"])

    def authorize(self, run, contract_hash, operation, user_event_id, *, ttl_seconds=900):
        """Trusted host only. User-event authenticity is the host's responsibility."""
        require(isinstance(user_event_id, str) and user_event_id.strip(), "user event required")
        require(type(ttl_seconds) is int and 1 <= ttl_seconds <= 3600, "invalid authorization TTL")
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "selected", "invalid authorization stage")
            require(s["mode"] in EXPLORE + DIRECT, "non-production mode")
            require(digest(s["contract"]) == contract_hash, "contract mismatch")
            require(operation == s["contract"]["operation"], "operation mismatch")
            require(not s["layout_only"] or operation == "layout", "layout only")
            now = time.time()
            require(c.execute("SELECT 1 FROM cel_user_events WHERE event_id=?", (user_event_id,)).fetchone() is None,
                    "user event replay")
            c.execute("INSERT INTO cel_user_events VALUES(?,?,?,?,?)",
                      (user_event_id, run, contract_hash, operation, now))
            s.update(stage="authorized", authorization={"run": run, "contract": contract_hash,
                     "operation": operation, "event": user_event_id, "used": False,
                     "expires_at": now + ttl_seconds})
            self._save(c, run, s)

    def revoke(self, run):
        """Trusted host only: revoke an unused grant; a fresh user event is required."""
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "authorized", "no unused authorization")
            s.update(stage="selected", authorization=None)
            self._save(c, run, s)

    def produce(self, run, contract_hash, operation, request_id):
        require(isinstance(request_id, str) and request_id.strip(), "request id required")
        with self._tx() as c:
            s = self._load(c, run)
            data = {"contract": s["contract"], "operation": operation, "request_id": request_id}
            require(s["contract"] is not None and digest(s["contract"]) == contract_hash,
                    "contract mismatch")
            require(operation == s["contract"]["operation"], "operation mismatch")
            if s["production"] and s["production"]["request_id"] == request_id:
                rid = s["production"]["receipt"]
                self._verify(c, run, rid, "production", data)
                return rid
            require(s["stage"] == "authorized", "production not authorized")
            a = s["authorization"]
            require(a and a["run"] == run and not a["used"] and
                    a["contract"] == contract_hash and a["operation"] == operation,
                    "authorization mismatch")
            require(a.get("expires_at", 0) > time.time(), "authorization expired; revoke and reauthorize")
            event = c.execute("SELECT run_id,contract_hash,operation FROM cel_user_events WHERE event_id=?",
                              (a["event"],)).fetchone()
            require(event == (run, contract_hash, operation), "authorization event mismatch")
            require(not s["layout_only"] or operation == "layout", "layout only")
            # MOCK only: actual computation produces a deterministic fixture, not an image.
            result = {"mock": True, "artifact": digest(data)}
            rid = self._receipt(c, run, "production", data, result)
            a["used"] = True
            s.update(stage="qa", production={"request_id": request_id, "receipt": rid})
            self._save(c, run, s)
            return rid

    def _production_result(self, c, run, s):
        p = s["production"]
        require(p is not None, "no production")
        return self._verify(c, run, p["receipt"], "production",
                            {"contract": s["contract"], "operation": s["contract"]["operation"],
                             "request_id": p["request_id"]})

    def qa(self, run):
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "qa", "invalid QA stage")
            result = self._production_result(c, run, s)
            data = {"production": s["production"]["receipt"], "artifact": result["artifact"],
                    "contract": digest(s["contract"])}
            # Independent deterministic mock check, NOT visual/semantic QA.
            passed = result["mock"] is True and len(result["artifact"]) == 64
            if not s["qa"]:
                s["qa"] = self._receipt(c, run, "qa", data, {"mock": True, "pass": passed})
                self._save(c, run, s)
            return s["qa"]

    def deliver(self, run):
        """Only MOCK delivery is available. Never returns a real production artifact."""
        with self._tx() as c:
            s = self._load(c, run)
            require(s["stage"] == "qa", "invalid delivery stage")
            result = self._production_result(c, run, s)
            data = {"production": s["production"]["receipt"], "artifact": result["artifact"],
                    "contract": digest(s["contract"])}
            require(self._verify(c, run, s["qa"], "qa", data)["pass"], "QA failed")
            s["stage"] = "mock_delivered"
            self._save(c, run, s)
            return {"status": "mock_delivered", "real_delivery": False, **result}

class ModelPort:
    """Allowlisted method dispatcher. Expose ONLY call as a remote tool, not Python object."""
    _allowed = frozenset(("research", "experiment", "submit_candidates", "review",
                          "publish", "produce", "qa", "deliver", "status"))

    def __init__(self, runtime, run):
        self._runtime, self._run = runtime, run

    def call(self, operation, *args, **kwargs):
        require(operation in self._allowed, "operation unavailable to model")
        return getattr(self._runtime, operation)(self._run, *args, **kwargs)
