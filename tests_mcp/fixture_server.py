"""Test subprocess only. Never used by the live CLI."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_public_research import FixtureProvider
from runtime.public_research import ResearchStore
from runtime.mcp_stdio import build_server

def main():
    p = argparse.ArgumentParser()
    p.add_argument("db")
    p.add_argument("session")
    p.add_argument("--fail-extract", action="store_true")
    a = p.parse_args()
    provider = FixtureProvider()
    provider.fail_extract = a.fail_extract
    store = ResearchStore(a.db, test_provider=provider)
    build_server(store, a.session).run(transport="stdio")

if __name__ == "__main__":
    main()
