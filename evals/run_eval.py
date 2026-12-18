"""Evaluate an LLM using the pilot-scorecard MCP server.

Two modes:
  --check-golden   Offline. Calls the scorecard code with each case's golden arguments and checks the
                   expected values, so the dataset itself is proven correct. No API key needed.
  (default)        Live. For each question, Claude gets the server's tools over MCP, answers, and is
                   scored on (1) calling the right tool and (2) an answer containing the right facts.
                   Needs ANTHROPIC_API_KEY.

Usage:
  python evals/run_eval.py --check-golden
  python evals/run_eval.py --model claude-haiku-5-5 --out evals/results.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pilot_scorecard import store, server  # noqa: E402

DATASET = ROOT / "evals" / "dataset.jsonl"
SYSTEM = ("You help an AI transformation lead judge AI pilots at a trading firm. Use the tools for any "
          "number; never guess figures. Answer in 1-3 plain sentences. If the tools cannot answer, say so. "
          "You recommend; humans decide.")


def load_cases():
    return [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]


def check_golden(cases) -> int:
    fns = {"evaluate_pilot": server.evaluate_pilot, "list_pilots": server.list_pilots,
           "portfolio_summary": server.portfolio_summary, "compare_seats_vs_api": server.compare_seats_vs_api}
    failures = checked = 0
    for c in cases:
        g = c["golden"]
        if g is None:
            print(f"{c['id']}  SKIP  (no-tool case)")
            continue
        checked += 1
        result = fns[g["tool"]](**g["args"])
        problems = []
        for k, v in g.get("expect", {}).items():
            got = result.get(k)
            if isinstance(v, float) and isinstance(got, (int, float)):
                ok = abs(got - v) < 0.01
            else:
                ok = got == v
            if not ok:
                problems.append(f"{k}: expected {v!r}, got {got!r}")
        if "expect_len" in g and len(result) != g["expect_len"]:
            problems.append(f"len: expected {g['expect_len']}, got {len(result)}")
        failures += bool(problems)
        print(f"{c['id']}  {'FAIL' if problems else 'OK  '}  {'; '.join(problems)}")
    print(f"\nGolden check: {checked - failures}/{checked} tool cases consistent with the scorecard code "
          f"({len(cases) - checked} no-tool cases are scored only in live mode)")
    return failures


async def run_case(client, model, case, data_path):
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    env = dict(os.environ, PILOT_SCORECARD_DATA=str(data_path), PYTHONPATH=str(ROOT / "src"))
    params = StdioServerParameters(command=sys.executable, args=["-m", "pilot_scorecard.server"], env=env)
    called, usage = [], {"input": 0, "output": 0}
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
                     for t in (await s.list_tools()).tools]
            messages = [{"role": "user", "content": case["question"]}]
            for _ in range(6):
                resp = client.messages.create(model=model, max_tokens=600, system=SYSTEM, tools=tools, messages=messages)
                usage["input"] += resp.usage.input_tokens
                usage["output"] += resp.usage.output_tokens
                messages.append({"role": "assistant", "content": resp.content})
                if resp.stop_reason != "tool_use":
                    break
                results = []
                for block in resp.content:
                    if block.type == "tool_use":
                        called.append(block.name)
                        out = await s.call_tool(block.name, block.input)
                        text = "\n".join(getattr(c, "text", "") for c in out.content)
                        results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": bool(out.is_error)})
                messages.append({"role": "user", "content": results})
            answer = " ".join(b.text for b in resp.content if b.type == "text")
    expected = [t for t in case["expected_tool"].split("|") if t]
    tool_ok = (not called) if not expected else any(t in called for t in expected)
    answer_ok = all(re.search(p, answer, re.I) for p in case["answer_regex"])
    return {"id": case["id"], "question": case["question"], "tools_called": called, "tool_ok": tool_ok,
            "answer_ok": answer_ok, "passed": tool_ok and answer_ok, "answer": answer, "usage": usage}


async def run_live(model, out):
    import anthropic
    client = anthropic.Anthropic()
    rows = []
    for case in load_cases():
        tmp = Path(tempfile.mkdtemp())
        data = tmp / "pilots.json"
        shutil.copy(store.DEFAULT_PATH, data)
        t0 = time.time()
        try:
            row = await run_case(client, model, case, data)
        finally:
            shutil.rmtree(tmp)
        row["seconds"] = round(time.time() - t0, 1)
        rows.append(row)
        print(f"{row['id']}  {'PASS' if row['passed'] else 'FAIL'}  tools={row['tools_called']}  {row['answer'][:90]!r}")
    n = len(rows)
    summary = {
        "model": model, "cases": n,
        "pass_rate": round(sum(r["passed"] for r in rows) / n, 3),
        "tool_selection_accuracy": round(sum(r["tool_ok"] for r in rows) / n, 3),
        "answer_fact_accuracy": round(sum(r["answer_ok"] for r in rows) / n, 3),
        "total_input_tokens": sum(r["usage"]["input"] for r in rows),
        "total_output_tokens": sum(r["usage"]["output"] for r in rows),
    }
    Path(out).write_text(json.dumps({"summary": summary, "cases": rows}, indent=2), encoding="utf-8")
    print("\n" + json.dumps(summary, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-golden", action="store_true")
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--out", default=str(ROOT / "evals" / "results.json"))
    a = ap.parse_args()
    if a.check_golden:
        sys.exit(1 if check_golden(load_cases()) else 0)
    asyncio.run(run_live(a.model, a.out))


if __name__ == "__main__":
    main()
