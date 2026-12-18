"""Smoke-tests the live eval loop with a fake model, so the harness is known to work before spending tokens."""
import asyncio
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import run_eval  # noqa: E402
from pilot_scorecard import store  # noqa: E402


class FakeMessages:
    def __init__(self):
        self.turn = 0

    def create(self, **kw):
        self.turn += 1
        u = NS(input_tokens=10, output_tokens=5)
        if self.turn == 1:
            assert any(t["name"] == "evaluate_pilot" for t in kw["tools"])
            return NS(stop_reason="tool_use", usage=u, content=[
                NS(type="tool_use", id="t1", name="evaluate_pilot", input={"name": "code review"})])
        last = kw["messages"][-1]["content"][0]["content"]
        assert '"recommendation"' in last and "Scale" in last
        return NS(stop_reason="end_turn", usage=u, content=[NS(type="text", text="Scale it: the effect is real.")])


class HarnessTests(unittest.TestCase):
    def test_loop_scores_a_pass(self):
        tmp = Path(tempfile.mkdtemp()); data = tmp / "p.json"
        shutil.copy(store.DEFAULT_PATH, data)
        case = next(c for c in run_eval.load_cases() if c["id"] == "q02")
        try:
            row = asyncio.run(run_eval.run_case(NS(messages=FakeMessages()), "fake", case, data))
        finally:
            shutil.rmtree(tmp)
        self.assertTrue(row["passed"], row)
        self.assertEqual(row["tools_called"], ["evaluate_pilot"])


if __name__ == "__main__":
    unittest.main()
