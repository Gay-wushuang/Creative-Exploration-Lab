import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from runtime.core import GateError
from runtime.public_research import ResearchStore, sample
from runtime.multi_research import MultiResearchStore
from test_public_research import FixtureProvider

class CrossFixture:
    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0
    def catalog(self):
        self.calls += 1
        if self.fail:
            raise OSError("fixture failure")
        raw = json.dumps({"status": "ok", "message": {"items": [
            {"DOI": "10.1234/test" + str(i), "title": ["Study " + str(i)],
             "abstract": "<p>" + "A fixture abstract. " * 12 + "</p>"} for i in range(6)]}})
        return {"url": "https://api.crossref.org/works", "raw": raw,
                "sha256": hashlib.sha256(raw.encode()).hexdigest(), "fetched_at": 0}

class MultiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.db"
        self.wiki = FixtureProvider()
        self.cross = CrossFixture()
        self.r = MultiResearchStore(self.db, test_provider=self.wiki, test_crossref=self.cross)
        self.sid = self.r.start("approved public query")
    def test_two_sources_and_seed_persistence(self):
        result = self.r.serendipity(self.sid)
        r = self.r.report(self.sid)
        self.assertEqual(r["available_random_providers"], ["crossref", "wikipedia"])
        self.assertEqual(r["events"]["random_draw"], sample(r["events"]["random_catalog"]["rows"], r["seed"]))
        self.assertEqual(result, self.r.serendipity(self.sid))
        self.assertEqual(self.cross.calls, 1)
        self.assertFalse(r["strict_exploration_pass"])
        self.assertNotIn("approved public query", json.dumps(self.wiki.calls))
    def test_fallback_frozen(self):
        self.cross.fail = True
        self.r.serendipity(self.sid)
        r = self.r.report(self.sid)
        self.cross.fail = False
        self.r.serendipity(self.sid)
        self.assertEqual(r["events"], self.r.report(self.sid)["events"])
        self.assertEqual(r["available_random_providers"], ["wikipedia"])
        self.assertEqual(r["provider_failures"][0]["provider"], "crossref")
        self.assertEqual(self.cross.calls, 1)
    def test_profile_separation(self):
        old = ResearchStore(self.db, test_provider=self.wiki)
        with self.assertRaises(GateError):
            old.report(self.sid)
        with self.assertRaises(GateError):
            self.r.report(old.start("test"))
    def test_crossref_selected_abstract(self):
        # Select a deterministic fixture seed, not a production redraw.
        with self.r.tx() as c:
            s = self.r._state(c, self.sid)
            s["seed"] = 1
            self.r._save(c, self.sid, s)
        # Exercise abstract branch regardless of the random fixture seed.
        from runtime import multi_research
        original = multi_research.sample
        def choose(rows, seed):
            return original([x for x in rows if x["source"] == "Crossref"], seed)
        with patch("runtime.multi_research.sample", side_effect=choose):
            r = self.r.serendipity(self.sid)
        self.assertEqual(r["article"]["evidence_type"], "publisher_metadata_abstract")
        self.assertNotIn("<p>", r["article"]["text"])
        self.assertEqual(self.r.report(self.sid)["environment"], "fixture")

    def test_same_page_body_fallback(self):
        original = self.wiki.get
        def provider(params):
            data = original(params)
            if params.get("exintro"):
                payload = json.loads(data["raw"])
                payload["query"]["pages"][0]["extract"] = "short"
                data["raw"] = json.dumps(payload)
                data["sha256"] = hashlib.sha256(data["raw"].encode()).hexdigest()
            return data
        self.wiki.get = provider
        result = self.r.knowledge(self.sid)
        self.assertEqual(result["article"]["evidence_type"], "article_body_extract")
        self.assertIn("intro_response", result)
        pages = [x["pageids"] for x in self.wiki.calls if "pageids" in x]
        self.assertEqual(pages, [42, 42])
