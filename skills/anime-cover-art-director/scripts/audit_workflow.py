#!/usr/bin/env python3
"""Offline validator for a single Creative Exploration Lab workflow ledger.

This checks the declared workflow contract only. It cannot prove that a host
actually opened a URL, executed a tool, generated an image, or validated a user.
Usage: python scripts/audit_workflow.py workflow-run.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

PATH_KEYS = ("knowledge_discovery", "serendipity", "transformation")
PATH_STATUSES = ("not_started", "pass", "partial", "blocked", "unverified", "not_applicable")
TASK_MODES = (
    "design_only", "select_then_produce", "direct_produce", "discussion_only",
    "implementation_only", "revision_only", "qa_only",
)
STAGES = (
    "intake", "briefed", "exploring", "review", "awaiting_selection", "selected",
    "authorized", "executing", "qa", "delivered", "discussion_complete", "blocked",
)
EXECUTION_STATUSES = ("not_started", "authorized", "started", "complete", "blocked", "cancelled")
EXECUTION_ACTIONS = ("none", "image_generation", "image_edit", "code_implementation", "document_edit", "other")
AUTHORIZATION_BASES = (
    "selection_under_select_then_produce", "explicit_direct_request",
    "explicit_implementation_request", "explicit_revision_request",
)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def public_url(value):
    if not nonempty(value):
        return False
    try:
        parsed = urlsplit(value.strip())
        return parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


def _error(errors, message):
    errors.append(message)


def _path_status(paths, key):
    value = paths.get(key)
    return value.get("status") if isinstance(value, dict) else None


def _validate_path(key, path, errors, warnings):
    if not isinstance(path, dict):
        _error(errors, f"paths.{key} 必须是对象")
        return
    status = path.get("status")
    if status not in PATH_STATUSES:
        _error(errors, f"paths.{key}.status 非法")
        return

    limitations = path.get("limitations", [])
    if not isinstance(limitations, list) or not all(nonempty(x) for x in limitations):
        _error(errors, f"paths.{key}.limitations 必须是字符串数组")
        limitations = []

    if status == "pass":
        if key == "knowledge_discovery":
            sources = path.get("sources")
            usable = isinstance(sources, list) and any(
                isinstance(s, dict)
                and public_url(s.get("url"))
                and s.get("status") in ("read", "verified")
                and nonempty(s.get("observation"))
                and nonempty(s.get("mechanism"))
                for s in sources
            )
            if not usable:
                _error(errors, "paths.knowledge_discovery 标记 pass，但缺少已读取来源、正文观察或机制提炼")
        elif key == "serendipity":
            seed_ok = type(path.get("seed")) is int or nonempty(path.get("random_service_state"))
            snapshots = path.get("source_snapshots")
            snapshot_ok = isinstance(snapshots, list) and any(
                isinstance(s, dict)
                and public_url(s.get("url"))
                and s.get("freshness") in ("fresh", "cached", "unknown")
                and isinstance(s.get("snapshot_sha256"), str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", s["snapshot_sha256"]) is not None
                for s in snapshots
            )
            selected = path.get("selected_items")
            item_ok = isinstance(selected, list) and any(
                isinstance(item, dict)
                and public_url(item.get("url"))
                and nonempty(item.get("evidence"))
                for item in selected
            )
            sampler = path.get("sampler")
            sampler_ok = (
                isinstance(sampler, dict)
                and sampler.get("executed") is True
                and sampler.get("result") == "complete"
                and nonempty(sampler.get("trace"))
            )
            if not seed_ok:
                _error(errors, "paths.serendipity 标记 pass，但缺少可复现 seed 或服务端随机状态")
            if not snapshot_ok:
                _error(errors, "paths.serendipity 标记 pass，但缺少真实来源快照 URL / SHA-256 / freshness")
            if not item_ok:
                _error(errors, "paths.serendipity 标记 pass，但缺少已读取条目的正文证据")
            if not sampler_ok:
                _error(errors, "paths.serendipity 标记 pass，但缺少已执行采样器的 complete 结果与轨迹")
        elif key == "transformation":
            if not nonempty(path.get("assumption")):
                _error(errors, "paths.transformation 标记 pass，但缺少待质疑的默认假设")
            if path.get("assumption_type") not in ("convention", "assumption"):
                _error(errors, "paths.transformation 只能反事实挑战惯例或假设，不能把用户硬约束当作可删除规则")
            if not nonempty(path.get("counterfactual")):
                _error(errors, "paths.transformation 标记 pass，但缺少反事实操作/新规则")
            if not nonempty(path.get("preserved_value")):
                _error(errors, "paths.transformation 标记 pass，但未说明保留的功能/价值")
    elif status in ("partial", "blocked", "unverified", "not_applicable"):
        if not limitations:
            _error(errors, f"paths.{key} 为 {status} 时必须记录 limitations / reason")
        warnings.append(f"路径 {key} 状态为 {status}；不能据此宣称完整三线研究全部通过")


def validate_ledger(data):
    """Return a machine-readable validation result; never performs host actions."""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return {
            "valid": False,
            "errors": ["工作流账本顶层必须是 JSON 对象"],
            "warnings": [],
            "execution_allowed": False,
            "workflow_status": "blocked",
        }

    if data.get("schema_version") != "1.0":
        _error(errors, "schema_version 必须为 1.0")

    task = data.get("task")
    if not isinstance(task, dict):
        _error(errors, "task 必须是对象")
        task = {}
    mode = task.get("mode")
    if mode not in TASK_MODES:
        _error(errors, f"task.mode 必须属于：{', '.join(TASK_MODES)}")
    route = task.get("route", "three_path_exploration")
    if not nonempty(task.get("request")):
        _error(errors, "task.request 必须记录本轮用户请求")
    if not nonempty(task.get("scope")):
        _error(errors, "task.scope 必须记录本轮对象/授权范围")

    stage = data.get("stage")
    if stage not in STAGES:
        _error(errors, "stage 状态非法")

    default_scope = list(PATH_KEYS) if route == "three_path_exploration" else []
    path_scope = task.get("path_scope", default_scope)
    if not isinstance(path_scope, list) or any(k not in PATH_KEYS for k in path_scope):
        _error(errors, "task.path_scope 只能使用 knowledge_discovery / serendipity / transformation")
        path_scope = []
    if len(path_scope) != len(set(path_scope)):
        _error(errors, "task.path_scope 不得重复")
    if route == "three_path_exploration" and set(path_scope) != set(PATH_KEYS):
        _error(errors, "three_path_exploration 默认必须包含三条研究路径；缩小范围时应使用 scoped_exploration 并记录范围")

    paths = data.get("paths", {})
    if not isinstance(paths, dict):
        _error(errors, "paths 必须是对象")
        paths = {}
    for key in paths:
        if key not in PATH_KEYS:
            _error(errors, f"未知研究路径键：{key}；候选方案编号 A/B/C 不可用作路径键")
    for key in path_scope:
        if key not in paths:
            _error(errors, f"缺少范围内研究路径：{key}")
        else:
            _validate_path(key, paths[key], errors, warnings)

    constraints = data.get("constraints", {})
    if not isinstance(constraints, dict):
        _error(errors, "constraints 必须是对象")
    else:
        for field in ("locked", "open", "reopened", "forbidden"):
            values = constraints.get(field, [])
            if not isinstance(values, list) or not all(nonempty(v) for v in values):
                _error(errors, f"constraints.{field} 必须是字符串数组")

    candidates = data.get("candidates", [])
    if not isinstance(candidates, list):
        _error(errors, "candidates 必须是数组")
        candidates = []
    candidate_ids = []
    for i, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            _error(errors, f"candidates[{i}] 必须是对象")
            continue
        cid = candidate.get("id")
        if cid not in ("A", "B", "C"):
            _error(errors, f"candidates[{i}].id 只能是 A/B/C；研究路径使用独立语义键")
        candidate_ids.append(cid)
        if not nonempty(candidate.get("core")):
            _error(errors, f"candidates[{i}].core 必须记录不可替代的核心创意")
        basis = candidate.get("path_basis", [])
        if not isinstance(basis, list) or any(k not in PATH_KEYS for k in basis):
            _error(errors, f"candidates[{i}].path_basis 必须引用研究路径语义键")
    if len(candidate_ids) != len(set(candidate_ids)):
        _error(errors, "候选方案 ID A/B/C 不得重复")

    review = data.get("review", {})
    if not isinstance(review, dict):
        _error(errors, "review 必须是对象")
        review = {}
    review_status = review.get("status", "not_started")
    if review_status not in ("not_started", "pass", "partial", "blocked", "unverified"):
        _error(errors, "review.status 非法")
    dimensions = review.get("dimensions", [])
    if not isinstance(dimensions, list):
        _error(errors, "review.dimensions 必须是数组")
        dimensions = []
    if review_status == "pass":
        if not candidates:
            _error(errors, "review 标记 pass，但没有可评审候选")
        if any(_path_status(paths, k) != "pass" for k in path_scope):
            _error(errors, "review 不得在范围内路径 partial/blocked/unverified 时标记完整 pass")
        if not dimensions or any(not isinstance(d, dict) or not nonempty(d.get("name")) or not nonempty(d.get("evidence")) for d in dimensions):
            _error(errors, "review 标记 pass 时，每个适用评审维度都必须有实际证据")
    elif review_status in ("partial", "blocked", "unverified"):
        if not nonempty(review.get("reason")):
            _error(errors, f"review 为 {review_status} 时必须记录 reason")
        warnings.append(f"候选评审状态为 {review_status}")

    selection = data.get("selection", {})
    if not isinstance(selection, dict):
        _error(errors, "selection 必须是对象")
        selection = {}
    confirmed = selection.get("confirmed") is True
    selected = selection.get("candidate")
    if confirmed:
        if selected not in candidate_ids:
            _error(errors, "selection.confirmed=true 时必须指向已存在的 A/B/C 候选")
        if not nonempty(selection.get("scope")):
            _error(errors, "已确认选择必须记录确认作用域")
    if stage == "selected" and not confirmed:
        _error(errors, "stage=selected 但 selection 尚未确认")
    if stage == "selected" and (not candidates or review_status not in ("pass", "partial")):
        _error(errors, "stage=selected 需要已形成候选并完成/部分完成评审")
    if stage in ("review", "awaiting_selection") and (not candidates or review_status not in ("pass", "partial")):
        _error(errors, f"stage={stage} 需要候选和已完成/部分完成的评审")

    execution = data.get("execution", {})
    if not isinstance(execution, dict):
        _error(errors, "execution 必须是对象")
        execution = {}
    authorized = execution.get("authorized") is True
    exec_status = execution.get("status", "not_started")
    action = execution.get("action", "none")
    basis = execution.get("basis")
    if exec_status not in EXECUTION_STATUSES:
        _error(errors, "execution.status 非法")
    if action not in EXECUTION_ACTIONS:
        _error(errors, "execution.action 非法")

    if authorized:
        if exec_status == "not_started":
            _error(errors, "execution.authorized=true 时 status 不能仍为 not_started")
        if mode in ("design_only", "discussion_only", "qa_only"):
            _error(errors, f"task.mode={mode} 不允许进入制作/执行授权")
        if not nonempty(execution.get("scope")) or not nonempty(execution.get("instruction")):
            _error(errors, "执行授权必须记录明确指令与授权范围")
        if basis not in AUTHORIZATION_BASES:
            _error(errors, "执行授权缺少有效 basis")
        if mode == "select_then_produce":
            if basis != "selection_under_select_then_produce" or not confirmed or selected not in candidate_ids:
                _error(errors, "select_then_produce 必须由用户确认一个现存候选后才可授权")
        elif mode == "direct_produce" and basis != "explicit_direct_request":
            _error(errors, "direct_produce 必须有明确的直接制作指令")
        elif mode == "implementation_only" and basis != "explicit_implementation_request":
            _error(errors, "implementation_only 必须有明确的实现指令")
        elif mode == "revision_only" and basis != "explicit_revision_request":
            _error(errors, "revision_only 必须有明确的修订指令")
        if action == "image_generation" and mode not in ("select_then_produce", "direct_produce"):
            _error(errors, "新图生成只能由 select_then_produce 或 direct_produce 明确授权")
    else:
        if exec_status in ("authorized", "started", "complete"):
            _error(errors, "execution.status 表示已授权/已执行，但 authorized=false")
        if stage in ("authorized", "executing", "delivered"):
            _error(errors, f"stage={stage} 但 execution 尚未授权")

    if stage in ("authorized", "executing", "delivered") and not authorized:
        _error(errors, f"stage={stage} 不能在未授权时发生")
    if mode in ("design_only", "discussion_only") and exec_status in ("started", "complete"):
        _error(errors, f"task.mode={mode} 不得记录已执行制作")

    qa = data.get("qa", {})
    if not isinstance(qa, dict):
        _error(errors, "qa 必须是对象")
        qa = {}
    qa_status = qa.get("status", "not_started")
    if qa_status not in ("not_started", "pass", "partial", "blocked", "unverified"):
        _error(errors, "qa.status 非法")
    qa_evidence = qa.get("evidence", [])
    qa_unverified = qa.get("unverified", [])
    if not isinstance(qa_evidence, list) or not all(nonempty(x) for x in qa_evidence):
        _error(errors, "qa.evidence 必须是字符串数组")
        qa_evidence = []
    if not isinstance(qa_unverified, list) or not all(nonempty(x) for x in qa_unverified):
        _error(errors, "qa.unverified 必须是字符串数组")
        qa_unverified = []
    if qa_status == "pass" and not qa_evidence:
        _error(errors, "qa 标记 pass 时必须记录实际验收证据")
    if qa_status in ("partial", "blocked", "unverified") and not qa_unverified:
        _error(errors, f"qa 为 {qa_status} 时必须记录未验证项/阻塞原因")
    if stage == "delivered" and qa_status not in ("pass", "partial"):
        _error(errors, "stage=delivered 需要 QA pass 或明确披露限制的 partial")

    valid = not errors
    if not valid:
        workflow_status = "blocked"
    elif any(_path_status(paths, k) in ("partial", "blocked", "unverified") for k in path_scope):
        workflow_status = "partial"
    elif review_status in ("partial", "blocked", "unverified") or qa_status == "partial":
        workflow_status = "partial"
    elif any(_path_status(paths, k) == "not_started" for k in path_scope):
        workflow_status = "in_progress"
    else:
        workflow_status = "valid"

    return {
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
        "execution_allowed": valid and authorized,
        "workflow_status": workflow_status,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, help="single-run JSON workflow ledger")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.ledger.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": [],
                          "execution_allowed": False, "workflow_status": "blocked"}, ensure_ascii=False, indent=2))
        return 2
    result = validate_ledger(data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
