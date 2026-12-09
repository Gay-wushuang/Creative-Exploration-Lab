"""Offline contract tests for CEL-ROUTE-002 workflow gates."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/anime-cover-art-director/scripts/audit_workflow.py"
spec = importlib.util.spec_from_file_location("audit_workflow", SCRIPT)
audit = importlib.util.module_from_spec(spec)


def ledger(mode="design_only", stage="selected"):
    return {
        "schema_version": "1.0",
        "task": {"mode": mode, "route": "three_path_exploration",
                 "path_scope": ["knowledge_discovery", "serendipity", "transformation"],
                 "request": "设计一个方案", "scope": "本轮设计对象"},
        "stage": stage,
        "constraints": {"locked": ["尺寸"], "open": ["构图"], "reopened": [], "forbidden": ["未经授权出图"]},
        "paths": {
            "knowledge_discovery": {"status": "pass", "sources": [{
                "title": "公开资料", "url": "https://example.org/research", "status": "read",
                "observation": "正文中可核实的观察", "mechanism": "提炼出的关系"}], "limitations": []},
            "serendipity": {"status": "pass", "seed": 12345, "source_snapshots": [{
                "url": "https://example.org/catalog", "freshness": "fresh",
                "snapshot_sha256": "a" * 64, "population": 8}],
                "selected_items": [{"url": "https://example.org/item", "evidence": "已读取正文的实际证据"}],
                "sampler": {"executed": True, "result": "complete", "trace": "--next output recorded"},
                "limitations": []},
            "transformation": {"status": "pass", "assumption": "常见版式必须固定为左右结构",
                "assumption_type": "convention", "counterfactual": "交换阅读方向并重排信息流",
                "preserved_value": "保留信息层级和阅读可达性", "limitations": []}},
        "candidates": [{"id": "B", "core": "候选 B 的核心机制", "path_basis": ["serendipity"]}],
        "review": {"status": "pass", "dimensions": [
            {"name": "creative", "evidence": "核心关系可辨认"},
            {"name": "expression", "evidence": "形式承载核心"},
            {"name": "constraints", "evidence": "硬约束逐项核对"}]},
        "selection": {"candidate": "B", "confirmed": True, "scope": "仅确认候选 B 的核心构图"},
        "execution": {"status": "not_started", "authorized": False, "action": "image_generation",
                      "basis": None, "scope": "", "instruction": ""},
        "qa": {"status": "not_started", "evidence": [], "unverified": []}}


class WorkflowGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot load audit_workflow.py")
        spec.loader.exec_module(audit)

    def check(self, data):
        return audit.validate_ledger(data)

    def test_design_only_selection_never_authorizes_image_generation(self):
        d = ledger("design_only", "selected")
        d["execution"].update({"authorized": True, "status": "started",
            "basis": "selection_under_select_then_produce", "scope": "按 B 出图",
            "instruction": "用户只说了 B"})
        r = self.check(d)
        self.assertFalse(r["valid"])
        self.assertTrue(any("design_only" in e for e in r["errors"]))

    def test_design_only_selection_without_production_is_valid(self):
        r = self.check(ledger("design_only", "selected"))
        self.assertTrue(r["valid"], r["errors"])
        self.assertFalse(r["execution_allowed"])

    def test_select_then_produce_requires_confirmed_candidate_and_scope(self):
        d = ledger("select_then_produce", "authorized")
        d["execution"].update({"authorized": True, "status": "authorized",
            "basis": "selection_under_select_then_produce", "scope": "只按 B 已确认的核心方案出图",
            "instruction": "先给 A/B/C，等我选字母再出图"})
        r = self.check(d)
        self.assertTrue(r["valid"], r["errors"])
        self.assertTrue(r["execution_allowed"])

    def test_select_then_produce_cannot_run_before_selection(self):
        d = ledger("select_then_produce", "authorized")
        d["selection"].update({"candidate": None, "confirmed": False})
        d["execution"].update({"authorized": True, "status": "started",
            "basis": "selection_under_select_then_produce", "scope": "方案 B",
            "instruction": "等待选择后制作"})
        r = self.check(d)
        self.assertFalse(r["valid"])
        self.assertTrue(any("selection" in e.lower() or "候选" in e for e in r["errors"]))

    def test_direct_produce_requires_explicit_request(self):
        d = ledger("direct_produce", "authorized")
        d["task"]["route"], d["task"]["path_scope"] = "direct_execution", []
        d["execution"].update({"authorized": True, "status": "authorized",
            "basis": "explicit_direct_request", "scope": "当前指定的单张图",
            "instruction": "直接生成图片"})
        r = self.check(d)
        self.assertTrue(r["valid"], r["errors"])

    def test_discussion_and_qa_modes_cannot_authorize_production(self):
        for mode in ("discussion_only", "qa_only"):
            d = ledger(mode, "qa" if mode == "qa_only" else "discussion_complete")
            d["execution"].update({"authorized": True, "status": "started",
                "basis": "explicit_direct_request", "scope": "x", "instruction": "x"})
            self.assertFalse(self.check(d)["valid"], mode)

    def test_discovery_pass_requires_read_source_and_observation(self):
        d = ledger()
        d["paths"]["knowledge_discovery"]["sources"][0]["status"] = "search_result_only"
        r = self.check(d)
        self.assertFalse(r["valid"])
        self.assertTrue(any("knowledge_discovery" in e for e in r["errors"]))

    def test_serendipity_pass_requires_real_sampler_trace_and_body_evidence(self):
        d = ledger()
        d["paths"]["serendipity"]["sampler"]["executed"] = False
        self.assertFalse(self.check(d)["valid"])
        d = ledger()
        d["paths"]["serendipity"]["selected_items"][0]["evidence"] = ""
        self.assertFalse(self.check(d)["valid"])

    def test_transformation_pass_requires_counterfactual_and_cannot_invalidate_hard_constraint(self):
        d = ledger()
        d["paths"]["transformation"]["assumption_type"] = "user_constraint"
        self.assertFalse(self.check(d)["valid"])
        d = ledger()
        d["paths"]["transformation"]["counterfactual"] = ""
        self.assertFalse(self.check(d)["valid"])

    def test_partial_path_requires_limitation_and_review_cannot_claim_full_pass(self):
        d = ledger()
        d["paths"]["serendipity"].update({"status": "partial", "limitations": ["宿主无法读取第二个来源"]})
        d["review"]["status"] = "pass"
        r = self.check(d)
        self.assertFalse(r["valid"])
        self.assertTrue(any("review" in e.lower() or "评审" in e for e in r["errors"]))

    def test_unknown_path_key_is_rejected_and_candidate_ids_remain_abc(self):
        d = ledger()
        d["paths"]["A"] = {"status": "pass"}
        self.assertFalse(self.check(d)["valid"])
        d = ledger()
        d["candidates"][0]["id"] = "knowledge_discovery"
        self.assertFalse(self.check(d)["valid"])

    def test_executing_stage_requires_authorization(self):
        self.assertFalse(self.check(ledger("design_only", "executing"))["valid"])

    def test_blank_workflow_template_is_a_valid_intake_record(self):
        p = ROOT / "skills/anime-cover-art-director/assets/workflow-run-template.json"
        r = self.check(json.loads(p.read_text(encoding="utf-8")))
        self.assertTrue(r["valid"], r["errors"])
        self.assertFalse(r["execution_allowed"])

    def test_malformed_path_record_returns_errors_instead_of_crashing(self):
        d = ledger()
        d["paths"]["serendipity"] = "not-an-object"
        r = self.check(d)
        self.assertFalse(r["valid"])
        self.assertTrue(r["errors"])

    def test_delivered_stage_requires_real_qa_evidence(self):
        d = ledger("direct_produce", "delivered")
        d["task"]["route"], d["task"]["path_scope"] = "direct_execution", []
        d["execution"].update({"authorized": True, "status": "complete", "action": "image_generation",
            "basis": "explicit_direct_request", "scope": "当前指定的单张图", "instruction": "直接生成图片"})
        self.assertFalse(self.check(d)["valid"])
        d["qa"] = {"status": "pass", "evidence": ["实际成图按用途检查通过"], "unverified": []}
        r = self.check(d)
        self.assertTrue(r["valid"], r["errors"])

    def test_scoped_revision_can_skip_exploration(self):
        d = ledger("revision_only", "authorized")
        d["task"]["route"], d["task"]["path_scope"] = "revision", []
        d["paths"], d["candidates"] = {}, []
        d["review"] = {"status": "not_started", "dimensions": []}
        d["selection"] = {"candidate": None, "confirmed": False, "scope": "只修改标题字号"}
        d["execution"].update({"authorized": True, "status": "authorized", "action": "image_edit",
            "basis": "explicit_revision_request", "scope": "只修改标题字号",
            "instruction": "只把标题放大，其余不动"})
        r = self.check(d)
        self.assertTrue(r["valid"], r["errors"])


if __name__ == "__main__":
    unittest.main()
