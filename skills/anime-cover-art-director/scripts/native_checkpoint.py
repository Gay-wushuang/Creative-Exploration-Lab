"""CEL-NATIVE-002..005. Declaration audit with local file integrity, NOT host enforcement."""
import argparse
import hashlib
import json
from pathlib import Path

from audit_workflow import validate_ledger, PATH_KEYS as PATHS
from audit_visual_execution import audit as audit_visual, CONTRACT, CHECKS

def filled(x):
    return isinstance(x, str) and bool(x.strip())

def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()

def candidate_binding(w, visual, candidate):
    return digest({"run_id": w["native"]["run_id"], "candidate": candidate,
        "constraints": w.get("constraints", {}), "paths": w.get("paths", {}),
        "review": w.get("review", {}), "exploration": (visual or {}).get("exploration")})

def artifact(record, root):
    if not isinstance(record, dict) or not filled(record.get("path")) or root is None:
        raise ValueError("local artifact record/root required")
    path = Path(record["path"])
    if path.is_absolute():
        raise ValueError("artifact path must be relative to root")
    root = Path(root).resolve(strict=True)
    path = (root / path).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("artifact outside root or not a file")
    h = hashlib.sha256()
    count = 0
    with path.open("rb") as f:
        while chunk := f.read(65536):
            count += len(chunk)
            if count > 64 * 1024 * 1024:
                raise ValueError("artifact too large")
            h.update(chunk)
    if not count or h.hexdigest() != record.get("sha256"):
        raise ValueError("artifact empty or digest mismatch")
    return h.hexdigest()

def checkpoint(stage, w, visual=None, root=None):
    errors = []
    result = {"mode": "native", "scope": "declaration_and_local_integrity",
              "trusted_execution": False}
    def need(ok, msg):
        if not ok:
            errors.append(msg)
    try:
        old = validate_ledger(w)
        errors.extend("workflow: " + e for e in old["errors"])
        task, ex = w.get("task", {}), w.get("execution", {})
        native = w.get("native", {})
        mode, kind = task.get("mode"), task.get("output_kind")
        need(kind in ("visual", "nonvisual"), "explicit task.output_kind required")
        image = ex.get("action") in ("image_generation", "image_edit")
        need(not image or kind == "visual", "image action requires visual output")
        is_visual = kind == "visual" or image
        need(filled(native.get("run_id")), "native.run_id required")
        need(not is_visual or isinstance(visual, dict), "visual ledger required")
        if visual is not None:
            va = audit_visual(visual)
            errors.extend("visual: " + e for e in va["errors"])
            need(visual.get("mode") == mode, "ledger mode mismatch")
            need((visual.get("route") != "nonvisual") == is_visual, "ledger output kind mismatch")
            need(visual.get("run_id") == native.get("run_id"), "ledger run mismatch")
        if errors:
            raise ValueError("base audit or required ledger failed")
        scope = task.get("path_scope", list(PATHS) if task.get("route", "three_path_exploration") == "three_path_exploration" else [])
        candidates = {c["id"]: c for c in w.get("candidates", [])}
        vc = {c.get("id"): c for c in (visual or {}).get("candidates", [])}
        if is_visual and candidates:
            need(len(vc) == len((visual or {}).get("candidates", [])) and set(vc) == set(candidates),
                 "visual candidate IDs mismatch")
            for cid, c in candidates.items():
                v = vc.get(cid, {})
                need(v.get("core") == c.get("core") and all(filled(v.get(k)) for k in CONTRACT),
                     "visual candidate contract mismatch: " + cid)
        if stage == "candidates":
            need(w.get("stage") in ("review", "awaiting_selection"), "invalid candidate stage")
            need(bool(scope) and all(w["paths"][p]["status"] == "pass" for p in scope), "incomplete research")
            need(w.get("review", {}).get("status") == "pass" and bool(candidates), "review incomplete")
            need(ex.get("authorized") is not True, "candidate checkpoint cannot authorize production")
            if is_visual:
                need(visual.get("route") == "visual_exploration" and visual.get("stage") in ("review", "selected"),
                     "visual exploration route/stage required")
                e = visual.get("exploration", {})
                exp = e.get("experiment", {})
                need(e.get("status") == "pass", "visual exploration incomplete")
                if exp.get("status") == "run":
                    rec = exp.get("artifact", {})
                    need(exp.get("output") == rec.get("path"), "experiment output mismatch")
                    artifact(rec, root)
                else:
                    need(exp.get("status") == "not_applicable" and filled(exp.get("reason")),
                         "experiment evidence or justified exemption required")
            if not errors:
                result["candidate_bindings"] = {cid: candidate_binding(w, visual, vc[cid] if is_visual else c) for cid, c in candidates.items()}
        elif stage in ("production", "delivery"):
            need(old["execution_allowed"], "production authorization missing")
            need(ex.get("action") != "none", "production action missing")
            need(w.get("stage") == ("authorized" if stage == "production" else "delivered"), "invalid workflow stage")
            need(ex.get("status") == ("authorized" if stage == "production" else "complete"), "invalid execution status")
            incomplete = bool(scope) and (any(w["paths"][p]["status"] != "pass" for p in scope)
                or w.get("review", {}).get("status") != "pass"
                or (is_visual and visual.get("exploration", {}).get("status") != "pass"))
            if incomplete:
                need(filled(native.get("degraded_acceptance")), "explicit acceptance of partial research required")
            contract = native.get("contract")
            need(isinstance(contract, dict) and filled(contract.get("core")), "frozen contract required")
            if not isinstance(contract, dict):
                raise ValueError("invalid contract")
            if is_visual:
                need(all(filled(contract.get(k)) for k in CONTRACT), "incomplete visual contract")
                auth = visual.get("authorization", {})
                need(auth.get("confirmed") is True and auth.get("instruction") == ex.get("instruction"),
                     "visual/workflow authorization mismatch")
                need(visual.get("stage") in (("selected", "producing") if stage == "production" else ("delivered",)),
                     "invalid visual stage")
                if visual.get("route") == "layout_only":
                    need(not image, "layout-only cannot repaint")
            selection = w.get("selection", {})
            if selection.get("confirmed") is True:
                cid = selection.get("candidate")
                expected = vc.get(cid) if is_visual else candidates.get(cid)
                need(expected is not None and contract == expected, "selected contract mismatch")
                if not incomplete:
                    need(native.get("published_binding") == candidate_binding(w, visual, expected),
                         "candidate publication binding mismatch")
                    if is_visual and visual.get("exploration", {}).get("experiment", {}).get("status") == "run":
                        artifact(visual["exploration"]["experiment"].get("artifact"), root)
            binding = {"run_id": native["run_id"], "contract_sha256": digest({"contract": contract,
                "constraints": w.get("constraints", {}), "action": ex.get("action"),
                "scope": ex.get("scope"), "instruction": ex.get("instruction"),
                "publication": native.get("published_binding"),
                "research": w.get("paths", {}), "review": w.get("review", {}),
                "exploration": (visual or {}).get("exploration"),
                "degraded_acceptance": native.get("degraded_acceptance")})}
            if stage == "production" and not errors:
                result["preflight_binding"] = binding
            if stage == "delivery":
                need(native.get("preflight_binding") == binding, "preflight binding mismatch")
                qa = w.get("qa", {})
                need(qa.get("status") == "pass" and bool(qa.get("evidence")), "QA not passed")
                if is_visual:
                    rec = native.get("output_artifact")
                    sha = artifact(rec, root)
                    action = {"image_generation": "image_generate", "image_edit": "image_edit"}.get(ex.get("action"))
                    if visual.get("route") == "layout_only":
                        action = "layout"
                    actions = visual.get("actions", [])
                    need(any((action is None or a.get("kind") == action) and
                             a.get("preflight_binding") == binding and a.get("output_sha256") == sha
                             for a in actions), "matching production action missing")
                    vq = visual.get("qa", {})
                    need(vq.get("status") == "pass" and vq.get("actual_output_observed") is True,
                         "actual visual output not verified")
                    need(vq.get("artifact_sha256") == sha and qa.get("artifact_sha256") == sha,
                         "QA output digest mismatch")
                    for k in CHECKS:
                        ch = vq.get("checks", {}).get(k, {})
                        need(ch.get("status") in ("pass", "not_applicable") and filled(ch.get("evidence")),
                             "visual QA incomplete: " + k)
                    for k in ("structure", "copy", "identity", "specification"):
                        need(vq.get("checks", {}).get(k, {}).get("status") == "pass" or
                             filled(vq.get("checks", {}).get(k, {}).get("not_applicable_reason")),
                             "hard QA requires pass or specific exemption: " + k)
        else:
            errors.append("unknown checkpoint")
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        errors.append(str(exc))
    result.update(allowed_by_declaration=not errors, errors=errors)
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("candidates", "production", "delivery"))
    p.add_argument("workflow", type=Path)
    p.add_argument("--visual", type=Path)
    p.add_argument("--artifact-root", type=Path)
    a = p.parse_args()
    try:
        result = checkpoint(a.stage, json.loads(a.workflow.read_text(encoding="utf-8")),
            json.loads(a.visual.read_text(encoding="utf-8")) if a.visual else None, a.artifact_root)
    except (OSError, ValueError, TypeError) as exc:
        result = {"allowed_by_declaration": False, "errors": [str(exc)], "mode": "native",
                  "scope": "declaration_and_local_integrity", "trusted_execution": False}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["allowed_by_declaration"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
