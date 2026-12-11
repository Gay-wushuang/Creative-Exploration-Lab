"""Real SDK client/server stdio protocol; provider fixtures explicitly segregated."""
import json
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from runtime.public_research import ResearchStore

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from test_public_research import FixtureProvider

TOOLS = {"cel_evidence_status", "cel_collect_knowledge", "cel_collect_serendipity"}

def body(result):
    if result.isError:
        raise AssertionError(str(result))
    if result.structuredContent is not None:
        return result.structuredContent
    return json.loads(result.content[0].text)

class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = str(Path(self.tmp.name) / "research.db")
        self.store = ResearchStore(self.db, test_provider=FixtureProvider())
        self.sid = self.store.start("public fixture one")
        self.other = self.store.start("public fixture two")

    @asynccontextmanager
    async def connect(self, sid=None, fail=False):
        args = ["-m", "tests_mcp.fixture_server", self.db, sid or self.sid]
        if fail:
            args.append("--fail-extract")
        params = StdioServerParameters(command=sys.executable, args=args, cwd=str(ROOT))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as client:
                await client.initialize()
                yield client

    async def test_discovery_and_annotations(self):
        async with self.connect() as c:
            tools = (await c.list_tools()).tools
            self.assertEqual({x.name for x in tools}, TOOLS)
            for t in tools:
                self.assertFalse(t.inputSchema.get("properties"))
                self.assertEqual(t.annotations.readOnlyHint, t.name == "cel_evidence_status")

    async def test_actual_calls_and_persistence(self):
        async with self.connect() as c:
            initial = body(await c.call_tool("cel_evidence_status", {}))
            self.assertEqual(initial["evidence"], {})
            one = body(await c.call_tool("cel_collect_knowledge", {}))
            self.assertEqual(one["operation_status"], "completed")
            two = body(await c.call_tool("cel_collect_serendipity", {}))
            self.assertEqual(two["operation_status"], "completed")
            self.assertEqual(two["environment"], "fixture")
            self.assertFalse(two["strict_exploration_pass"])
            self.assertFalse(two["production_authorized"])
            self.assertIn("random_draw", two["evidence"])
            self.assertIn("knowledge_extract", two["evidence"])
        async with self.connect() as c:
            repeat = body(await c.call_tool("cel_collect_serendipity", {}))
            self.assertEqual(repeat["evidence"], two["evidence"])
            self.assertEqual(repeat["seed"], two["seed"])

    async def test_other_session_argument_cannot_switch_scope(self):
        self.store.knowledge(self.other)
        async with self.connect() as c:
            attempt = await c.call_tool("cel_evidence_status", {"session": self.other})
            if not attempt.isError:
                self.assertEqual(body(attempt)["session"], self.sid)
                self.assertEqual(body(attempt)["evidence"], {})
            valid = body(await c.call_tool("cel_evidence_status", {}))
            self.assertEqual(valid["session"], self.sid)
            self.assertEqual(valid["evidence"], {})

    async def test_model_cannot_authorize_or_produce(self):
        async with self.connect() as c:
            for name in ("authorize", "produce", "start", "revoke", "cel_authorize", "cel_generate_image"):
                with self.subTest(name=name):
                    r = await c.call_tool(name, {})
                    self.assertTrue(r.isError)

    async def test_failure_budget_and_draw_reuse(self):
        async with self.connect(fail=True) as c:
            for _ in range(3):
                r = body(await c.call_tool("cel_collect_serendipity", {}))
                self.assertEqual(r["operation_status"], "failed")
            draw = r["evidence"]["random_draw"]
        async with self.connect(fail=False) as c:
            blocked = body(await c.call_tool("cel_collect_serendipity", {}))
            self.assertEqual(blocked["operation_status"], "blocked")
            self.assertEqual(blocked["evidence"]["random_draw"], draw)
            self.assertNotIn("random_extract", blocked["evidence"])
            self.assertEqual(len(blocked["failures"]), 3)

if __name__ == "__main__":
    unittest.main()
