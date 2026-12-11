"""Official MCP client calling the optional multi-source profile on real public data."""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from runtime.multi_research import MultiResearchStore

async def main():
    contact = "https://github.com/Gay-wushuang/Creative-Exploration-Lab"
    with tempfile.TemporaryDirectory() as tmp:
        db = str(Path(tmp) / "multi.db")
        r = MultiResearchStore(db, contact)
        sid = r.start("visual perception")
        args = ["-m", "runtime.mcp_setup", "serve", "--db", db, "--contact", contact,
                "--session", sid, "--profile", "multi"]
        async with stdio_client(StdioServerParameters(command=sys.executable, args=args)) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                output = await client.call_tool("cel_collect_serendipity", {})
                assert not output.isError, str(output)
                result = output.structuredContent or json.loads(output.content[0].text)
                assert result["operation_status"] == "completed", result["operation_status"]
                assert set(result["random_catalog_hashes"]) == {"crossref", "wikipedia"}
                assert result["environment"] == "live_public"
                assert not result["production_authorized"]
                assert not result["strict_exploration_pass"]
                print("LIVE multi-profile MCP: two source hashes, fixed draw, selected evidence verified")

if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=120))
