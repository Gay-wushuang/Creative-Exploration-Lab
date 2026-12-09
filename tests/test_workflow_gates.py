"""Offline contract tests for CEL-ROUTE-002 workflow gates."""
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/anime-cover-art-director/scripts/audit_workflow.py"
spec = importlib.util.spec_from_file_location("audit_workflow", SCRIPT)
audit = importlib.util.module_from_spec(spec)


def ledger(mode="design_only", stage="selected"):
    return {
        "schema_version": "1.0",
        "task": {
            "mode": mode,
            "route": "three_path_exploration",
            "path_scope": ["knowledge_discovery", "serendipity", "transformation"],
            "request": "设计一个方案",
            "scope": "本轮设计对象",
        },
        "stage": stage,
        "constraints": {"locked": ["尺寸"], "open": ["构图"], "reopened": [], "forbidden": ["未经授权出图"]},
        "paths": {
            "knowledge_discovery": {
                "status": "pass",
                "sources": [{
                    "title": "公开资料",
                    "url": "https://example.org/research",
                    "status": "read",
                    "observation": "正文中可核实的观察",
                    "mechanism": "提炼出的关系",
                }],
                "limitations": [],
            },
            "serendipity": {
                "status": "pass",
                "seed": 12345,
                "source_snapshots": [{
                    "url": "https://example.org/catalog",
                    "freshness": "fresh",
                    "snapshot_sha256": "a" * 64,
                    "population": 8,
                }],
                "selected_items": [{
                    "url": "https://example.org/item",
                    "evidence": "已读取正文的实际证据",
                }],
                "sampler": {"executed": True, "result": "complete", "trace": "--next output recorded"},
                "limitations": [],
            },
            "transformation": {
                "status": "pass",
                "assumption": "常见版式必须固定为左右结构",
                "assumption_type": "convention",
                "counterfactual": "交换阅读方向并重排信息流",
                "preserved_value": "保留信息层级和阅读可达性",
                "limitations": [],
            },
        },
        "candidates": [{"id": "B", "core": "候选 B 的核心机制", "path_basis": ["serendipity"]}],
        "review": {
            "status": "pass",
            "dimensions": [
                {"name": "creative", "evidence": "核心关系可辨认"},
                {"name": "expression", "evidence": "形式承载核心"},
                {"name": "constraints", "evidence": "硬约束逐项核对"},
            ],
        },
        "selection": {"candidate": "B", "confirmed": True, "scope": "仅确认候选 B 的核心构图"},
        "execution": {
            "status": "not_started",
            "authorized": False,
            "action": "image_generation",
            "basis": None,
            "scope": "",
            "instruction": "",
        },
        "qa": {"status": "not_started", "evidence": [], "unverified": []},
    }


class WorkflowGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if spec is None or spec.loader is None:
            raise RuntimeError("cannot load audit_workflow.py")
        spec.loader.exec_module(audit)

    def check(self, data):
        return audit.validate_ledger(data)

    def test_design_only_selection_never_authorizes_image_generation(self):
        data = ledger("design_only", "selected")
        data["execution"].update({
            "authorized": True,
            "status": "started",
            "basis": "selection_under_select_then_produce",
            "scope": "按 B 出图",
            "instruction": "用户只说了 B",
        })
        result = self.check(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("design_only" in e for e in result["errors"]))

    def test_design_only_selection_without_production_is_valid(self):
        result = self.check(ledger("design_only", "selected"))
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["execution_allowed"])

    def test_select_then_produce_requires_confirmed_candidate_and_scope(self):
        data = ledger("select_then_produce", "authorized")
        data["execution"].update({
            "authorized": True,
            "status": "authorized",
            "basis": "selection_under_select_then_produce",
            "scope": "只按 B 已確認的核心方案出圖",
            "instruction": "先給 A/B/C，等我選字母再出圖",
        })
        result = self.check(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertTrue(result["execution_allowed"])

    def test_select_then_produce_cannot_run_before_selection(self):
        data = ledger("select_then_produce", "authorized")
        data["selection"].update({"candidate": None, "confirmed": False})
        data["execution"].update({
            "authorized": True,
            "status": "started",
            "basis": "selection_under_select_then_produce",
            "scope": "方案 B",
            "instruction": "等待选择后制作",
        })
        result = self.check(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("selection" in e.lower() or "候选" in e for e in result["errors"]))

    def test_direct_produce_requires_explicit_request(self):
        data = ledger("direct_produce", "authorized")
        data["task"]["route"] = "direct_execution"
        data["task"]["path_scope"] = []
        data["execution"].update({
            "authorized": True,
            "status": "authorized",
            "basis": "explicit_direct_request",
            "scope": "当前指定的单张图",
            "instruction": "直接生成图片",
        })
        result = self.check(data)
        self.assertTrue(result["valid"], result["errors"])

    def test_discussion_and_qa_modes_cannot_authorize_production(self):
        for mode in ("discussion_only", "qa_only"):
            data = ledger(mode, "qa" if mode == "qa_only" else "discussion_complete")
            data["execution"].update({"authorized": True, "status": "started", "basis": "explicit_direct_request", "scope": "x", "instruction": "x"})
            result = self.check(data)
            self.assertFalse(result["valid"], mode)

    def test_discovery_pass_requires_read_source_and_observation(self):
        data = ledger()
        data["paths"]["knowledge_discovery"]["sources"][0]["status"] = "search_result_only"
        result = self.check(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("knowledge_discovery" in e for e in result["errors"]))

    def test_serendipity_pass_requires_real_sampler_trace_and_body_evidence(self):
        data = ledger()
        data["paths"]["serendipity"]["sampler"]["executed"] = False
        result = self.check(data)
        self.assertFalse(result["valid"])
        data = ledger()
        data["paths"]["serendipity"]["selected_items"][0]["evidence"] = ""
        result = self.check(data)
        self.assertFalse(result["valid"])

    def test_transformation_pass_requires_counterfactual_and_cannot_invalidate_hard_constraint(self):
        data = ledger()
        data["paths"]["transformation"]["assumption_type"] = "user_constraint"
        result = self.check(data)
        self.assertFalse(result["valid"])
        data = ledger()
        data["paths"]["transformation"]["counterfactual"] = ""
        result = self.check(data)
        self.assertFalse(result["valid"])

    def test_partial_path_requires_limitation_and_review_cannot_claim_full_pass(self):
        data = ledger()
        data["paths"]["serendipity"].update({"status": "partial", "limitations": ["宿主无法读取第二个来源"]})
        data["review"]["status"] = "pass"
        result = self.check(data)
        self.assertFalse(result["valid"])
        self.assertTrue(any("review" in e.lower() or "评审" in e for e in result["errors"]))

    def test_unknown_path_key_is_rejected_and_candidate_ids_remain_abc(self):
        data = ledger()
        data["paths"]["A"] = {"status": "pass"}
        result = self.check(data)
        self.assertFalse(result["valid"])
        data = ledger()
        data["candidates"][0]["id"] = "knowledge_discovery"
        result = self.check(data)
        self.assertFalse(result["valid"])

    def test_executing_stage_requires_authorization(self):
        data = ledger("design_only", "executing")
        result = self.check(data)
        self.assertFalse(result["valid"])

    def test_blank_workflow_template_is_a_valid_intake_record(self):
        import json
        template = ROOT / "skills/anime-cover-art-director/assets/workflow-run-template.json"
        data = json.loads(template.read_text(encoding="utf-8"))
        result = self.check(data)
        self.assertTrue(result["valid"], result["errors"])
        self.assertFalse(result["execution_allowed"])

    def test_malformed_path_record_returns_errors_instead_of_crashing(self):
        data = ledger()
        data["paths"]["serendipity"] = "not-an-object"
        result = self.check(data)
        self.assertFalse(result["valid"])
        self.assertTrue(result["errors"])

    def test_delivered_stage_requires_real_qa_evidence(self):
        data = ledger("direct_produce", "delivered")
        data["task"]["route"] = "direct_execution"
        data["task"]["path_scope"] = []
        data["execution"].update({
            "authorized": True,
            "status": "complete",
            "action": "image_generation",
            "basis": "explicit_direct_request",
            "scope": "当前指定的单张图",
            "instruction": "直接生成图片",
        })
        result = self.check(data)
        self.assertFalse(result["valid"])
        data["qa"] = {"status": "pass", "evidence": ["实际成图按用途检查通过"], "unverified": []}
        result = self.check(data)
        self.assertTrue(result["valid"], result["errors"])

    def test_scoped_revision_can_skip_exploration(self):
        data = ledger("revision_only", "authorized")
        data["task"]["route"] = "revision"
        data["task"]["path_scope"] = []
        data["paths"] = {}
        data["candidates"] = []
        data["review"] = {"status": "not_started", "dimensions": []}
        data["selection"] = {"candidate": None, "confirmed": False, "scope": "只修改标题字号"}
        data["execution"].update({
            "authorized": True,
            "status": "authorized",
            "action": "image_edit",
            "basis": "explicit_revision_request",
            "scope": "只修改标题字号",
            "instruction": "只把标题放大，其余不动",
        })
        result = self.check(data)
        self.assertTrue(result["valid"], result["errors"])


if __name__ == "__main__":
    unittest.main()
