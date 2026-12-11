import copy
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from runtime.core import Runtime, GateError, PATHS, digest

def contract(core="C", op="image_generate"):
    return {"core": core, "scope": "one mock artifact", "visible_evidence": "structure", "operation": op}

class RuntimeGates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "test.db"
        self.r = Runtime(self.db)
        self.run = self.r.start("design_only", "synthetic brief")
        self.port = self.r.model_port(self.run)
        self.cs = {k: contract(k) for k in "ABC"}

    def explore(self):
        for p in PATHS:
            self.port.call("research", p)
        self.port.call("experiment")
        self.port.call("submit_candidates", self.cs)
        self.port.call("review")
        self.port.call("publish")

    def selected(self):
        self.explore()
        return self.r.select(self.run, "C")

    def authorized(self):
        h = self.selected()
        self.r.authorize(self.run, h, "image_generate", "trusted-event-1")
        return h

    def test_end_to_end_mock_only(self):
        h = self.authorized()
        p = self.port.call("produce", h, "image_generate", "request-1")
        self.assertEqual(p, self.port.call("produce", h, "image_generate", "request-1"))
        self.port.call("qa")
        result = self.port.call("deliver")
        self.assertEqual(result["status"], "mock_delivered")
        self.assertFalse(result["real_delivery"])

    def test_no_research_no_candidate(self):
        with self.assertRaises(GateError):
            self.port.call("submit_candidates", self.cs)
        with self.assertRaises(GateError):
            self.port.call("publish")
        self.assertEqual(self.r.status(self.run)["stage"], "research")

    def test_no_experiment_no_candidate(self):
        for p in PATHS:
            self.port.call("research", p)
        with self.assertRaises(GateError):
            self.port.call("submit_candidates", self.cs)

    def test_no_review_no_publication(self):
        for p in PATHS:
            self.port.call("research", p)
        self.port.call("experiment")
        self.port.call("submit_candidates", self.cs)
        with self.assertRaises(GateError):
            self.port.call("publish")

    def test_selection_not_authorization(self):
        h = self.selected()
        with self.assertRaises(GateError):
            self.port.call("produce", h, "image_generate", "request-1")

    def test_model_cannot_call_privileged_operations(self):
        for method in ("start", "select", "authorize", "_save", "_receipt", "_tx"):
            with self.subTest(method=method), self.assertRaises(GateError):
                self.port.call(method)

    def test_contract_mismatch(self):
        h = self.selected()
        with self.assertRaises(GateError):
            self.r.authorize(self.run, digest(self.cs["B"]), "image_generate", "event")
        self.r.authorize(self.run, h, "image_generate", "event")
        with self.assertRaises(GateError):
            self.port.call("produce", digest(self.cs["B"]), "image_generate", "request")
        with self.assertRaises(GateError):
            self.port.call("produce", h, "layout", "request")

    def test_frozen_contract_not_alias(self):
        self.explore()
        self.cs["C"]["core"] = "replaced"
        h = self.r.select(self.run, "C")
        self.assertNotEqual(h, digest(self.cs["C"]))
        self.assertEqual(self.r.status(self.run)["contract"]["core"], "C")

    def test_no_delivery_without_qa(self):
        h = self.authorized()
        self.port.call("produce", h, "image_generate", "request")
        with self.assertRaises(GateError):
            self.port.call("deliver")
        self.assertEqual(self.r.status(self.run)["stage"], "qa")

    def test_direct_route_does_not_require_research(self):
        run = self.r.start("direct_produce", "direct", contract=contract())
        h = digest(contract())
        self.r.authorize(run, h, "image_generate", "event")
        self.r.produce(run, h, "image_generate", "request")
        self.r.qa(run)
        self.assertFalse(self.r.deliver(run)["real_delivery"])

    def test_layout_route_rejects_repaint(self):
        with self.assertRaises(GateError):
            self.r.start("revision_only", "layout", contract=contract(), layout_only=True)
        c = contract(op="layout")
        run = self.r.start("revision_only", "layout", contract=c, layout_only=True)
        with self.assertRaises(GateError):
            self.r.authorize(run, digest(c), "image_generate", "event")
        self.r.authorize(run, digest(c), "layout", "event")
        self.r.produce(run, digest(c), "layout", "request")

    def test_nonproduction_modes(self):
        for mode in ("discussion_only", "qa_only"):
            run = self.r.start(mode, "no production")
            with self.assertRaises(GateError):
                self.r.authorize(run, "x", "image_generate", "event")

    def test_idempotent_research(self):
        p = PATHS[0]
        self.assertEqual(self.port.call("research", p), self.port.call("research", p))

    def test_recovery(self):
        h = self.authorized()
        other = Runtime(self.db)
        self.assertEqual(other.status(self.run)["stage"], "authorized")
        other.produce(self.run, h, "image_generate", "request")
        self.assertEqual(Runtime(self.db).status(self.run)["stage"], "qa")

    def test_concurrent_consumption(self):
        h = self.authorized()
        def invoke(i):
            try:
                return self.r.produce(self.run, h, "image_generate", str(i))
            except GateError:
                return None
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(invoke, range(2)))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_cross_run_receipt_rejected(self):
        rid = self.port.call("research", PATHS[0])
        second = self.r.start("design_only", "synthetic brief")
        with self.r._tx() as c:
            with self.assertRaises(GateError):
                self.r._verify(c, second, rid, PATHS[0])

    def test_tampered_output_rejected(self):
        rid = self.port.call("research", PATHS[0])
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE cel_receipts SET output=? WHERE id=?", ('{}', rid))
        with self.assertRaises(GateError):
            self.port.call("research", PATHS[0])

    def test_fake_receipt_rejected(self):
        with self.r._tx() as c:
            s = self.r._load(c, self.run)
            s["research"][PATHS[0]] = "invented"
            self.r._save(c, self.run, s)
        with self.assertRaises(GateError):
            self.port.call("research", PATHS[0])

    def test_no_second_production(self):
        h = self.authorized()
        self.port.call("produce", h, "image_generate", "request-1")
        with self.assertRaises(GateError):
            self.port.call("produce", h, "image_generate", "request-2")

    def test_failed_qa_refuses_delivery(self):
        h = self.authorized()
        self.port.call("produce", h, "image_generate", "request")
        self.port.call("qa")
        # Inject a trusted failure fixture to exercise the gate, not a public API.
        with self.r._tx() as c:
            s = self.r._load(c, self.run)
            result = self.r._production_result(c, self.run, s)
            data = {"production": s["production"]["receipt"], "artifact": result["artifact"],
                    "contract": h}
            s["qa"] = self.r._receipt(c, self.run, "qa", data, {"mock": True, "pass": False})
            self.r._save(c, self.run, s)
        with self.assertRaises(GateError):
            self.port.call("deliver")

    def test_user_event_cannot_replay_across_runs(self):
        h = self.authorized()
        run = self.r.start("direct_produce", "direct", contract=contract())
        with self.assertRaisesRegex(GateError, "replay"):
            self.r.authorize(run, digest(contract()), "image_generate", "trusted-event-1")

    def test_revoke_requires_new_event(self):
        h = self.authorized()
        self.r.revoke(self.run)
        with self.assertRaises(GateError):
            self.port.call("produce", h, "image_generate", "request")
        with self.assertRaisesRegex(GateError, "replay"):
            self.r.authorize(self.run, h, "image_generate", "trusted-event-1")
        self.r.authorize(self.run, h, "image_generate", "fresh-event")
        self.port.call("produce", h, "image_generate", "request")

    def test_expired_grant(self):
        from unittest.mock import patch
        h = self.authorized()
        with patch("runtime.core.time.time", return_value=self.r.status(self.run)["authorization"]["expires_at"]+1):
            with self.assertRaisesRegex(GateError, "expired"):
                self.port.call("produce", h, "image_generate", "request")
        self.assertEqual(self.r.status(self.run)["stage"], "authorized")

if __name__ == "__main__":
    unittest.main()
