"""Local mock demo; no network or API calls."""
import argparse
import json
from .core import Runtime, PATHS, VERSION

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True, help="trusted host SQLite file")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run a synthetic mock-only workflow")
    status = sub.add_parser("status")
    status.add_argument("run_id")
    args = p.parse_args()
    r = Runtime(args.db)
    if args.command == "status":
        print(json.dumps(r.status(args.run_id), ensure_ascii=False, indent=2))
        return
    run = r.start("select_then_produce", "synthetic demo; no user assets")
    port = r.model_port(run)
    for path in PATHS:
        port.call("research", path)
    port.call("experiment")
    port.call("submit_candidates", {
        k: {"core": "fixture " + k, "scope": "demo", "visible_evidence": "mock",
            "operation": "image_generate"} for k in "ABC"})
    port.call("review")
    port.call("publish")
    # Synthetic trusted host selection and authorization for the demo only.
    h = r.select(run, "C")
    r.authorize(run, h, "image_generate", "demo-event")
    port.call("produce", h, "image_generate", "demo-request")
    port.call("qa")
    print(json.dumps({"version": VERSION, "run_id": run, **port.call("deliver")},
                     ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
