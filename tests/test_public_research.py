import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from runtime.core import GateError
from runtime.public_research import ResearchStore, API, Wikimedia, sample

class FixtureProvider:
    def __init__(self):
        self.calls = []
        self.fail_extract = False
    def get(self, params):
        self.calls.append(dict(params))
        if params.get("list") == "random":
            data = {"query": {"random": [{"id": i, "title": "Topic " + str(i)}
                                         for i in range(1, 13)]}}
        elif params.get("list") == "search":
            data = {"query": {"search": [{"pageid": 42, "title": "Knowledge"}]}}
        else:
            if self.fail_extract:
                raise OSError("fixture network failure")
            data = {"query": {"pages": [{"pageid": params["pageids"], "title": "Article",
                                         "extract": "A synthetic fixture paragraph. " * 8}]}}
        raw = json.dumps(data)
        return {"url": API, "raw": raw, "sha256": hashlib.sha256(raw.encode()).hexdigest(),
                "fetched_at": 0}

class PublicResearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "research.db"
        self.p = FixtureProvider()
        self.r = ResearchStore(self.db, test_provider=self.p)
        self.sid = self.r.start("approved public query")

    def test_knowledge_extract(self):
        out = self.r.knowledge(self.sid)
        self.assertEqual(out["article"]["page_id"], 42)
        self.assertEqual(self.p.calls[0]["srsearch"], "approved public query")
        self.assertEqual(self.r.report(self.sid)["environment"], "fixture")

    def test_random_has_no_theme_and_is_reproducible(self):
        out = self.r.serendipity(self.sid)
        self.assertNotIn("approved public query", json.dumps(self.p.calls))
        report = self.r.report(self.sid)
        cat = report["events"]["random_catalog"]
        draw = report["events"]["random_draw"]
        self.assertEqual(draw, sample(cat["rows"], report["seed"]))
        self.assertEqual(out["article"]["page_id"], draw["sample"][0]["item"]["page_id"])

    def test_no_redraw_on_restart(self):
        first = self.r.serendipity(self.sid)
        p = FixtureProvider()
        resumed = ResearchStore(self.db, test_provider=p)
        self.assertEqual(first, resumed.serendipity(self.sid))
        self.assertEqual(p.calls, [])

    def test_failure_keeps_draw_and_records_failure(self):
        self.p.fail_extract = True
        with self.assertRaises(OSError):
            self.r.serendipity(self.sid)
        before = self.r.report(self.sid)
        self.assertEqual(before["failures"][0]["op"], "random_extract")
        self.p.fail_extract = False
        self.r.serendipity(self.sid)
        after = self.r.report(self.sid)
        self.assertEqual(before["seed"], after["seed"])
        self.assertEqual(before["events"]["random_draw"], after["events"]["random_draw"])
        self.assertEqual(sum(x.get("list") == "random" for x in self.p.calls), 1)

    def test_fixture_cannot_be_promoted(self):
        live = ResearchStore(self.db, "https://github.com/Gay-wushuang/Creative-Exploration-Lab")
        with self.assertRaises(GateError):
            live.report(self.sid)

    def test_report_never_claims_full_cel(self):
        self.r.knowledge(self.sid)
        self.r.serendipity(self.sid)
        self.assertFalse(self.r.report(self.sid)["strict_exploration_pass"])

    def test_tampering_is_rejected(self):
        self.r.serendipity(self.sid)
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE research_events SET body='{}' WHERE op='random_draw'")
        with self.assertRaises(GateError):
            self.r.report(self.sid)

    def test_cross_session_event_rejected(self):
        self.r.serendipity(self.sid)
        sid2 = self.r.start("another approved query")
        with self.r.tx() as c:
            original = self.r._state(c, self.sid)
            s = self.r._state(c, sid2)
            s["random_catalog"] = original["random_catalog"]
            self.r._save(c, sid2, s)
        with self.assertRaises(GateError):
            self.r.report(sid2)

    def test_empty_query_denied(self):
        with self.assertRaises(GateError):
            self.r.start(" ")

if __name__ == "__main__":
    unittest.main()
