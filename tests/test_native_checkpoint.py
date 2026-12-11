"""Adversarial declaration tests: synthetic fixtures, not live tool proof."""
import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"skills/anime-cover-art-director/scripts"))
from native_checkpoint import checkpoint, CONTRACT, CHECKS
from audit_visual_execution import DIMENSIONS
from test_workflow_gates import ledger

class NativeCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.rec = self.file("experiment.svg", b"<svg/>")
        self.out = self.file("output.png", b"fixture bytes, not a real image")
        self.w = ledger("design_only", "review")
        self.w["task"]["output_kind"] = "visual"
        self.w["execution"]["action"] = "none"
        self.w["selection"] = {"confirmed": False, "candidate": None, "scope": ""}
        self.w["native"] = {"run_id": "fixture-001"}
        self.contract = {"id": "B", **{k: "specific " + k for k in CONTRACT}}
        self.contract["core"] = self.w["candidates"][0]["core"]
        self.v = {"schema_version": "1.0", "mode": "design_only", "route": "visual_exploration",
                  "stage": "review", "run_id": "fixture-001",
                  "exploration": {"status": "pass", "dimensions": {k: {
                    "alternatives": ["first", "second"], "decision": "first", "impact": "visible change"
                    } for k in DIMENSIONS},
                    "experiment": {"status": "run", "tool": "fixture", "output": self.rec["path"],
                      "observation": "fixture", "impact": "change", "limitations": "synthetic", "artifact": self.rec}},
                  "candidates": [copy.deepcopy(self.contract)], "authorization": {"confirmed": False, "instruction": ""},
                  "actions": [], "qa": {"status": "not_started", "checks": {}}}

    def file(self, name, data):
        (self.root / name).write_bytes(data)
        return {"path": name, "sha256": hashlib.sha256(data).hexdigest()}

    def check(self, stage, w=None, v="default"):
        return checkpoint(stage, self.w if w is None else w,
                          self.v if v == "default" else v, self.root)

    def ok(self, result):
        self.assertTrue(result["allowed_by_declaration"], result["errors"])
        self.assertFalse(result["trusted_execution"])

    def reject(self, result):
        self.assertFalse(result["allowed_by_declaration"], result)

    def authorize(self):
        r = self.check("candidates")
        self.ok(r)
        self.w["task"]["mode"] = "select_then_produce"
        self.w["stage"] = "authorized"
        self.w["selection"] = {"candidate": "B", "confirmed": True, "scope": "B"}
        self.w["execution"].update(authorized=True, status="authorized", action="image_generation",
            basis="selection_under_select_then_produce", scope="B only", instruction="按 B 出图")
        self.w["native"].update(contract=copy.deepcopy(self.contract), published_binding=r["candidate_bindings"]["B"])
        self.v.update(mode="select_then_produce", route="selected_visual", stage="selected",
                      authorization={"confirmed": True, "instruction": "按 B 出图"})

    def delivery(self):
        self.authorize()
        r = self.check("production")
        self.ok(r)
        self.w["native"].update(preflight_binding=r["preflight_binding"], output_artifact=self.out)
        self.w.update(stage="delivered", qa={"status": "pass", "evidence": ["fixture observation"],
                      "unverified": [], "artifact_sha256": self.out["sha256"]})
        self.w["execution"]["status"] = "complete"
        self.v["actions"] = [{"kind": "image_generate", "preflight_binding": r["preflight_binding"], "output_sha256": self.out["sha256"]}]
        self.v.update(stage="delivered", qa={"status": "pass", "actual_output_observed": True,
                      "artifact_sha256": self.out["sha256"],
                      "checks": {k: {"status": "pass", "evidence": "fixture observation"} for k in CHECKS}})

    def test_valid_candidates(self): self.ok(self.check("candidates"))
    def test_pass_without_evidence(self):
        self.w["paths"]["knowledge_discovery"]["sources"] = []
        self.reject(self.check("candidates"))
    def test_partial_path(self):
        self.w["paths"]["serendipity"].update(status="partial", limitations=["unavailable"])
        self.reject(self.check("candidates"))
    def test_visual_missing(self): self.reject(self.check("candidates", v=None))
    def test_kind_missing(self):
        del self.w["task"]["output_kind"]
        self.reject(self.check("candidates", v=None))
    def test_visual_experiment_missing(self):
        self.v["exploration"]["experiment"] = {}
        self.reject(self.check("candidates"))
    def test_experiment_digest_changed(self):
        (self.root / self.rec["path"]).write_bytes(b"changed")
        self.reject(self.check("candidates"))
    def test_experiment_path_missing(self):
        (self.root / self.rec["path"]).unlink()
        self.reject(self.check("candidates"))
    def test_experiment_waiver(self):
        self.v["exploration"]["experiment"] = {"status": "not_applicable", "reason": "fixture no information gain"}
        self.ok(self.check("candidates"))
    def test_visual_contract_mismatch(self):
        self.v["candidates"][0]["core"] = "wrong"
        self.reject(self.check("candidates"))
    def test_nonvisual(self):
        self.w["task"]["output_kind"] = "nonvisual"
        self.ok(self.check("candidates", v=None))
    def test_no_auth(self): self.reject(self.check("production"))
    def test_valid_production(self):
        self.authorize()
        self.ok(self.check("production"))
    def test_selected_contract_changed(self):
        self.authorize()
        self.w["native"]["contract"]["structure"] = "different"
        self.reject(self.check("production"))
    def test_published_binding_changed(self):
        self.authorize()
        self.w["native"]["published_binding"] = "wrong"
        self.reject(self.check("production"))
    def test_layout_repaint(self):
        self.authorize()
        self.v["route"] = "layout_only"
        self.reject(self.check("production"))
    def test_image_disguised_as_nonvisual(self):
        self.authorize()
        self.w["task"]["output_kind"] = "nonvisual"
        self.reject(self.check("production", v=None))
    def test_run_mismatch(self):
        self.authorize()
        self.v["run_id"] = "other"
        self.reject(self.check("production"))
    def test_auth_mismatch(self):
        self.authorize()
        self.v["authorization"]["instruction"] = "按 A 出图"
        self.reject(self.check("production"))
    def test_valid_delivery(self):
        self.delivery()
        self.ok(self.check("delivery"))
    def test_delivery_visual_missing(self):
        self.delivery()
        self.reject(self.check("delivery", v=None))
    def test_delivery_unobserved(self):
        self.delivery()
        self.v["qa"]["actual_output_observed"] = False
        self.reject(self.check("delivery"))
    def test_delivery_failed_structure(self):
        self.delivery()
        self.v["qa"]["checks"]["structure"]["status"] = "failed"
        self.reject(self.check("delivery"))
    def test_delivery_no_preflight(self):
        self.delivery()
        del self.w["native"]["preflight_binding"]
        self.reject(self.check("delivery"))
    def test_delivery_scope_changed(self):
        self.delivery()
        self.w["execution"]["scope"] = "expanded"
        self.reject(self.check("delivery"))
    def test_delivery_changed_file(self):
        self.delivery()
        (self.root / self.out["path"]).write_bytes(b"changed")
        self.reject(self.check("delivery"))
    def test_delivery_wrong_qa_digest(self):
        self.delivery()
        self.v["qa"]["artifact_sha256"] = self.rec["sha256"]
        self.reject(self.check("delivery"))
    def test_artifact_outside_root(self):
        self.delivery()
        self.w["native"]["output_artifact"]["path"] = "../missing"
        self.reject(self.check("delivery"))
    def test_direct_visual(self):
        self.authorize()
        self.w["task"].update(mode="direct_produce", route="direct_execution", path_scope=[])
        self.w["selection"] = {"confirmed": False}
        self.w["candidates"] = []
        self.w["review"] = {"status": "not_started", "dimensions": []}
        self.w["execution"]["basis"] = "explicit_direct_request"
        self.v.update(mode="direct_produce", candidates=[])
        self.ok(self.check("production"))
    def test_experiment_changed_after_selection(self):
        self.authorize()
        self.v["exploration"]["experiment"]["observation"] = "changed"
        self.reject(self.check("production"))
    def test_delivery_no_matching_action(self):
        self.delivery()
        self.v["actions"] = []
        self.reject(self.check("delivery"))
    def test_partial_accepted_explicitly(self):
        self.authorize()
        self.w["paths"]["serendipity"].update(status="partial", limitations=["fixture unavailable"])
        self.w["review"] = {"status": "partial", "reason": "incomplete"}
        self.reject(self.check("production"))
        self.w["native"]["degraded_acceptance"] = "fixture user explicitly accepts partial research"
        self.ok(self.check("production"))
    def test_invalid_workflow_type(self):
        self.reject(checkpoint("candidates", [], root=self.root))

if __name__ == "__main__":
    unittest.main()
