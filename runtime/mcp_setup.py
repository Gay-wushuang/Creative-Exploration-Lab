"""Local operator preparation for Secure MCP Tunnel; never handles API secrets."""
import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from runtime.multi_research import MultiResearchStore
from runtime.public_research import ResearchStore

def command(db, contact, sid, profile):
    args = [sys.executable, str(Path(__file__).resolve()), "serve",
            "--db", str(Path(db).resolve()), "--contact", contact, "--session", sid, "--profile", profile]
    return subprocess.list2cmdline(args) if os.name == "nt" else shlex.join(args)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("prepare", "serve"))
    p.add_argument("--db", required=True)
    p.add_argument("--contact", required=True)
    p.add_argument("--profile", choices=("single", "multi"), default="multi")
    p.add_argument("--public-query")
    p.add_argument("--session")
    a = p.parse_args()
    if a.action == "prepare":
        if not a.public_query or a.session:
            p.error("prepare needs approved public query and no session")
        path = Path(a.db).expanduser().resolve()
        if not path.parent.is_dir():
            p.error("database parent must exist")
        cls = MultiResearchStore if a.profile == "multi" else ResearchStore
        sid = cls(path, a.contact).start(a.public_query)
        print(json.dumps({"session": sid, "profile": a.profile,
                          "mcp_command": command(path, a.contact, sid, a.profile),
                          "chatgpt_connected": False}, ensure_ascii=False, indent=2))
    else:
        if not a.session or a.public_query or not Path(a.db).is_file():
            p.error("serve requires existing database and session")
        from runtime.mcp_stdio import build_server
        cls = MultiResearchStore if a.profile == "multi" else ResearchStore
        build_server(cls(a.db, a.contact), a.session).run(transport="stdio")

if __name__ == "__main__":
    main()
