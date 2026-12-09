#!/usr/bin/env python3
"""Offline validator for a single Creative Exploration Lab workflow ledger.

Checks declared fields only. It cannot prove that the host opened a URL,
executed a tool, generated an image, or completed human/visual QA.
Usage: python scripts/audit_workflow.py workflow-run.json
"""
import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

PATH_KEYS = ("knowledge_discovery", "serendipity", "transformation")
PATH_STATUSES = ("not_started", "pass", "partial", "blocked", "unverified", "not_applicable")
TASK_MODES = ("design_only", "select_then_produce", "direct_produce", "discussion_only",
              "implementation_only", "revision_only", "qa_only")
STAGES = ("intake", "briefed", "exploring", "review", "awaiting_selection", "selected",
          "authorized", "executing", "qa", "delivered", "discussion_complete", "blocked")
EXECUTION_STATUSES = ("not_started", "authorized", "started", "complete", "blocked", "cancelled")
EXECUTION_ACTIONS = ("none", "image_generation", "image_edit", "code_implementation", "document_edit", "other")
AUTHORIZATION_BASES = ("selection_under_select_then_produce", "explicit_direct_request",
                       "explicit_implementation_request", "explicit_revision_request")


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def public_url(value):
    if not nonempty(value):
        return False
    try:
        p = urlsplit(value.strip())
        return p.scheme in ("http", "https") and bool(p.hostname) and not p.username and not p.password
    except ValueError:
        return False


def path_status(paths, key):
    value = paths.get(key)
    return value.get("status") if isinstance(value, dict) else None


def validate_path(key, path, errors, warnings):
    if not isinstance(path, dict):
        errors.append(f"paths.{key} 必须是对象")
        return
    status = path.get("status")
    if status not in PATH_STATUSES:
        errors.append(f"paths.{key}.status 非法")
        return
    limits = path.get("limitations", [])
    if not isinstance(limits, list) or not all(nonempty(x) for x in limits):
        errors.append(f"paths.{key}.limitations 必须是字符串数组")
        limits = []
    if status == "pass":
        if key == "knowledge_discovery":
            sources = path.get("sources")
            ok = isinstance(sources, list) and any(
                isinstance(x, dict) and public_url(x.get("url"))
                and x.get("status") in ("read", "verified")
                and nonempty(x.get("observation")) and nonempty(x.get("mechanism"))
                for x in sources)
            if not ok:
                errors.append("paths.knowledge_discovery 标记 pass，但缺少已读取来源、正文观察或机制提炼")
        elif key == "serendipity":
            seed_ok = type(path.get("seed")) is int or nonempty(path.get("random_service_state"))
            snapshots = path.get("source_snapshots")
            snapshot_ok = isinstance(snapshots, list) and any(
                isinstance(x, dict) and public_url(x.get("url"))
                and x.get("freshness") in ("fresh", "cached", "unknown")
                and isinstance(x.get("snapshot_sha256"), str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", x["snapshot_sha256"]) is not None
                for x in snapshots)
            items = path.get("selected_items")
            item_ok = isinstance(items, list) and any(
                isinstance(x, dict) and public_url(x.get("url")) and nonempty(x.get("evidence"))
                for x in items)
            sampler = path.get("sampler")
            sampler_ok = isinstance(sampler, dict) and sampler.get("executed") is True \
                and sampler.get("result") == "complete" and nonempty(sampler.get("trace"))
            if not seed_ok:
                errors.append("paths.serendipity 标记 pass，但缺少可复现 seed 或服务端随机状态")
            if not snapshot_ok:
                errors.append("paths.serendipity 标记 pass，但缺少真实来源快照 URL / SHA-256 / freshness")
            if not item_ok:
                errors.append("paths.serendipity 标记 pass，但缺少已读取条目的正文证据")
            if not sampler_ok:
                errors.append("paths.serendipity 标记 pass，但缺少已执行采样器的 complete 结果与轨迹")
        else:
            if not nonempty(path.get("assumption")):
                errors.append("paths.transformation 标记 pass，但缺少待质疑的默认假设")
            if path.get("assumption_type") not in ("convention", "assumption"):
                errors.append("paths.transformation 只能反事实挑战惯例或假设，不能把用户硬约束当作可删除规则")
            if not nonempty(path.get("counterfactual")):
                errors.append("paths.transformation 标记 pass，但缺少反事实操作/新规则")
            if not nonempty(path.get("preserved_value")):
                errors.append("paths.transformation 标记 pass，但未说明保留的功能/价值")
    elif status in ("partial", "blocked", "unverified", "not_applicable"):
        if not limits:
            errors.append(f"paths.{key} 为 {status} 时必须记录 limitations / reason")
        warnings.append(f"路径 {key} 状态为 {status}；不能据此宣称完整三线研究全部通过")


def validate_ledger(data):
    errors, warnings = [], []
    if not isinstance(data, dict):
        return {"valid": False, "errors": ["工作流账本顶层必须是 JSON 对象"],
                "warnings": [], "execution_allowed": False, "workflow_status": "blocked"}
    if data.get("schema_version") != "1.0":
        errors.append("schema_version 必须为 1.0")

    task = data.get("task")
    if not isinstance(task, dict):
        errors.append("task 必须是对象")
        task = {}
    mode = task.get("mode")
    if mode not in TASK_MODES:
        errors.append("task.mode 必须是有效任务模式")
    route = task.get("route", "three_path_exploration")
    if not nonempty(task.get("request")):
        errors.append("task.request 必须记录本轮用户原始请求")
    if not nonempty(task.get("scope")):
        errors.append("task.scope 必须记录本轮对象/范围")

    stage = data.get("stage")
    if stage not in STAGES:
        errors.append("stage 状态非法")
    default_scope = list(PATH_KEYS) if route == "three_path_exploration" else []
    scope = task.get("path_scope", default_scope)
    if not isinstance(scope, list) or any(x not in PATH_KEYS for x in scope):
        errors.append("task.path_scope 只能使用 knowledge_discovery / serendipity / transformation")
        scope = []
    if len(scope) != len(set(scope)):
        errors.append("task.path_scope 不得重复")
    if route == "three_path_exploration" and set(scope) != set(PATH_KEYS):
        errors.append("three_path_exploration 必须包含三条路径；缩小范围时使用 scoped_exploration")

    paths = data.get("paths", {})
    if not isinstance(paths, dict):
        errors.append("paths 必须是对象")
        paths = {}
    for key in paths:
        if key not in PATH_KEYS:
            errors.append(f"未知研究路径键：{key}；候选 A/B/C 不可用作路径键")
    for key in scope:
        if key not in paths:
            errors.append(f"缺少范围内研究路径：{key}")
        else:
            validate_path(key, paths[key], errors, warnings)

    constraints = data.get("constraints", {})
    if not isinstance(constraints, dict):
        errors.append("constraints 必须是对象")
    else:
        for field in ("locked", "open", "reopened", "forbidden"):
            values = constraints.get(field, [])
            if not isinstance(values, list) or not all(nonempty(x) for x in values):
                errors.append(f"constraints.{field} 必须是字符串数组")

    candidates = data.get("candidates", [])
    if not isinstance(candidates, list):
        errors.append("candidates 必须是数组")
        candidates = []
    ids = []
    for i, item in enumerate(candidates):
        if not isinstance(item, dict):
            errors.append(f"candidates[{i}] 必须是对象")
            continue
        cid = item.get("id")
        if cid not in ("A", "B", "C"):
            errors.append(f"candidates[{i}].id 只能是 A/B/C；研究路径使用语义键")
        ids.append(cid)
        if not nonempty(item.get("core")):
            errors.append(f"candidates[{i}].core 必须记录核心创意")
        basis = item.get("path_basis", [])
        if not isinstance(basis, list) or any(x not in PATH_KEYS for x in basis):
            errors.append(f"candidates[{i}].path_basis 必须引用研究路径语义键")
    if len(ids) != len(set(ids)):
        errors.append("候选方案 ID A/B/C 不得重复")

    review = data.get("review", {})
    if not isinstance(review, dict):
        errors.append("review 必须是对象")
        review = {}
    review_status = review.get("status", "not_started")
    if review_status not in ("not_started", "pass", "partial", "blocked", "unverified"):
        errors.append("review.status 非法")
    dimensions = review.get("dimensions", [])
    if not isinstance(dimensions, list):
        errors.append("review.dimensions 必须是数组")
        dimensions = []
    if review_status == "pass":
        if not candidates:
            errors.append("review 标记 pass，但没有可评审候选")
        if any(path_status(paths, k) != "pass" for k in scope):
            errors.append("review 不得在范围内路径 partial/blocked/unverified 时标记完整 pass")
        if not dimensions or any(not isinstance(x, dict) or not nonempty(x.get("name"))
                                 or not nonempty(x.get("evidence")) for x in dimensions):
            errors.append("review 标记 pass 时，每个适用评审维度都必须有实际证据")
    elif review_status in ("partial", "blocked", "unverified"):
        if not nonempty(review.get("reason")):
            errors.append(f"review 为 {review_status} 时必须记录 reason")
        warnings.append(f"候选评审状态为 {review_status}")

    selection = data.get("selection", {})
    if not isinstance(selection, dict):
        errors.append("selection 必须是对象")
        selection = {}
    confirmed = selection.get("confirmed") is True
    selected = selection.get("candidate")
    if confirmed:
        if selected not in ids:
            errors.append("selection.confirmed=true 时必须指向已存在的 A/B/C 候选")
        if not nonempty(selection.get("scope")):
            errors.append("已确认选择必须记录确认作用域")
    if stage == "selected" and not confirmed:
        errors.append("stage=selected 但 selection 尚未确认")
    if stage in ("review", "awaiting_selection", "selected") and (
            not candidates or review_status not in ("pass", "partial")):
        errors.append(f"stage={stage} 需要候选和已完成/部分完成的评审")

    execution = data.get("execution", {})
    if not isinstance(execution, dict):
        errors.append("execution 必须是对象")
        execution = {}
    authorized = execution.get("authorized") is True
    status = execution.get("status", "not_started")
    action = execution.get("action", "none")
    basis = execution.get("basis")
    if status not in EXECUTION_STATUSES:
        errors.append("execution.status 非法")
    if action not in EXECUTION_ACTIONS:
        errors.append("execution.action 非法")
    if authorized:
        if status == "not_started":
            errors.append("execution.authorized=true 时 status 不能仍为 not_started")
        if mode in ("design_only", "discussion_only", "qa_only"):
            errors.append(f"task.mode={mode} 不允许进入制作/执行授权")
        if not nonempty(execution.get("scope")) or not nonempty(execution.get("instruction")):
            errors.append("执行授权必须记录明确指令与授权范围")
        if basis not in AUTHORIZATION_BASES:
            errors.append("执行授权缺少有效 basis")
        if mode == "select_then_produce" and (
                basis != "selection_under_select_then_produce" or not confirmed or selected not in ids):
            errors.append("select_then_produce 必须由用户确认一个现存候选后才可授权")
        if mode == "direct_produce" and basis != "explicit_direct_request":
            errors.append("direct_produce 必须有明确的直接制作指令")
        if mode == "implementation_only" and basis != "explicit_implementation_request":
            errors.append("implementation_only 必须有明确的实现指令")
        if mode == "revision_only" and basis != "explicit_revision_request":
            errors.append("revision_only 必须有明确的修订指令")
        if action == "image_generation" and mode not in ("select_then_produce", "direct_produce"):
            errors.append("新图生成只能由 select_then_produce 或 direct_produce 明确授权")
    else:
        if status in ("authorized", "started", "complete"):
            errors.append("execution.status 表示已授权/已执行，但 authorized=false")
        if stage in ("authorized", "executing", "delivered"):
            errors.append(f"stage={stage} 但 execution 尚未授权")
    if stage in ("authorized", "executing", "delivered") and not authorized:
        errors.append(f"stage={stage} 不能在未授权时发生")
    if mode in ("design_only", "discussion_only") and status in ("started", "complete"):
        errors.append(f"task.mode={mode} 不得记录已执行制作")

    qa = data.get("qa", {})
    if not isinstance(qa, dict):
        errors.append("qa 必须是对象")
        qa = {}
    qa_status = qa.get("status", "not_started")
    if qa_status not in ("not_started", "pass", "partial", "blocked", "unverified"):
        errors.append("qa.status 非法")
    evidence = qa.get("evidence", [])
    unverified = qa.get("unverified", [])
    if not isinstance(evidence, list) or not all(nonempty(x) for x in evidence):
        errors.append("qa.evidence 必须是字符串数组")
        evidence = []
    if not isinstance(unverified, list) or not all(nonempty(x) for x in unverified):
        errors.append("qa.unverified 必须是字符串数组")
        unverified = []
    if qa_status == "pass" and not evidence:
        errors.append("qa 标记 pass 时必须记录实际验收证据")
    if qa_status in ("partial", "blocked", "unverified") and not unverified:
        errors.append(f"qa 为 {qa_status} 时必须记录未验证项/阻塞原因")
    if stage == "delivered" and qa_status not in ("pass", "partial"):
        errors.append("stage=delivered 需要 QA pass 或明确披露限制的 partial")

    valid = not errors
    if not valid:
        workflow_status = "blocked"
    elif any(path_status(paths, k) in ("partial", "blocked", "unverified") for k in scope):
        workflow_status = "partial"
    elif review_status in ("partial", "blocked", "unverified") or qa_status == "partial":
        workflow_status = "partial"
    elif any(path_status(paths, k) == "not_started" for k in scope):
        workflow_status = "in_progress"
    else:
        workflow_status = "valid"
    return {"valid": valid, "errors": errors, "warnings": warnings,
            "execution_allowed": valid and authorized, "workflow_status": workflow_status}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, help="single-run JSON workflow ledger")
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.ledger.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"valid": False, "errors": [str(exc)], "warnings": [],
                          "execution_allowed": False, "workflow_status": "blocked"},
                         ensure_ascii=False, indent=2))
        return 2
    result = validate_ledger(data)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
