"""End-to-end: start the real MCP server over stdio and call it like an agent would."""
import asyncio
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from pilot_scorecard import store


async def _run(env):
    params = StdioServerParameters(command=sys.executable, args=["-m", "pilot_scorecard.server"], env=env)
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            res = await s.call_tool("evaluate_pilot", {"name": "code review"})
            rec = await s.call_tool("record_week", {"name": "triage", "value": 11})
            return tools, res, rec


def _payload(result):
    if getattr(result, "structured_content", None):
        sc = result.structured_content
        return sc.get("result", sc)
    return json.loads(result.content[0].text)


class ServerTests(unittest.TestCase):
    def test_tools_and_calls(self):
        tmp = tempfile.mkdtemp()
        path = Path(tmp) / "pilots.json"
        shutil.copy(store.DEFAULT_PATH, path)
        env = dict(os.environ, PILOT_SCORECARD_DATA=str(path))
        try:
            tools, res, rec = asyncio.run(_run(env))
        finally:
            data = json.loads(path.read_text())
            shutil.rmtree(tmp)
        self.assertEqual(tools, ["compare_seats_vs_api", "evaluate_pilot", "list_pilots", "portfolio_summary", "record_week"])
        self.assertEqual(_payload(res)["recommendation"], "Scale")
        self.assertEqual(_payload(rec)["weeks_live"], 4)
        self.assertEqual(data["pilots"][1]["weekly"][-1], 11)


if __name__ == "__main__":
    unittest.main()
