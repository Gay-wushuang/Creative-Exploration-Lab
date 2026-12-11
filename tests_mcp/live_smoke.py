"""Real stdio client + real public API, synthetic public query only."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from runtime.public_research import ResearchStore

async def main():
    contact = "https://github.com/Gay-wushuang/Creative-Exploration-Lab"
    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "live.db")
        store = ResearchStore(db, contact)
        sid = store.start("visual perception")
        params = StdioServerParameters(command=sys.executable, args=[
            "-m", "runtime.mcp_stdio", "--db", db, "--contact", contact, "--session", sid])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                assert names == {"cel_evidence_status", "cel_collect_knowledge", "cel_collect_serendipity"}
                for name in ("cel_collect_knowledge", "cel_collect_serendipity"):
                    result = await client.call_tool(name, {})
                    assert not result.isError, str(result)
                    data = result.structuredContent or json.loads(result.content[0].text)
                    assert data["operation_status"] == "completed", data["operation_status"]
                    assert data["environment"] == "live_public"
                    assert not data["strict_exploration_pass"]
                    assert not data["production_authorized"]
                assert len(store.report(sid)["events"]) == 5
                print("LIVE MCP stdio: initialized, listed tools, public research + random draw completed; strict remains false")
if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=120))
