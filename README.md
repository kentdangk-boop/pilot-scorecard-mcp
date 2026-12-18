# pilot-scorecard-mcp

An MCP server that answers one question for an AI transformation team: **did this AI pilot actually work, and is it worth what it costs?**

Teams adopt AI bottom-up. The hard part is not building the next agent, it is telling a real effect from a good week, and deciding what to scale, fix or stop. This server puts that discipline behind tools any MCP client (Claude Code, Claude Desktop, an internal agent) can call.

## What it does

| Tool | Type | What it returns |
|---|---|---|
| `list_pilots` | read | Every pilot, its team, metric and weeks live |
| `evaluate_pilot(name)` | read | Baseline median, noise band, weeks beyond noise, effect real?, adoption, net monthly saving, payback, recommended decision |
| `portfolio_summary` | read | All pilots, how many are proven, and the proven net monthly saving |
| `compare_seats_vs_api(...)` | read | Seats vs pay-per-token cost for a user group, cache-aware, with the break-even usage multiple |
| `record_week(name, value)` | write | Appends one weekly metric value and returns the updated evaluation |

Recommendations are advice. The only write tool appends data; scale and stop calls stay with a person.

## The rules

- **Baseline** = median of the weeks before the pilot (from Git, Jira or support history, so nobody waits for one).
- **Noise band** = 2 x the standard deviation of those baseline weeks (configurable).
- A week counts only if it lands **outside the band in the better direction**.
- The effect is **real** after 3 such weeks (configurable).
- **Stop** after 6 weeks live with no real effect. **Hold** anything without security sign-off. **Scale** when the effect is real, net saving is positive and weekly adoption is at least 60%. Otherwise **Fix: cost**, **Fix: adoption** or **Running**.
- Hours saved are measured on their own (time logs or a two-question weekly survey), never read off the headline metric.

These match the *Pilot scorecard* tab of the companion Excel workbook, so the spreadsheet and the agent give the same answer.

## Where the LLM is and where it is not

| Step | Done by |
|---|---|
| Statistics, payback, cost math, recommendation rules | Plain Python (deterministic, unit tested) |
| Understanding the question, picking the tool and arguments | LLM |
| Explaining the result in plain words | LLM |
| Final scale / fix / stop decision | A person |

Numbers never come from the model. If a tool cannot answer, the model is told to say so.

## Run it

```bash
git clone https://github.com/kentdangk-boop/pilot-scorecard-mcp
cd pilot-scorecard-mcp
pip install -e .
pilot-scorecard-mcp            # stdio server
```

Claude Code:

```bash
claude mcp add pilot-scorecard -- pilot-scorecard-mcp
```

Claude Desktop (`claude_desktop_config.json`):

```json
{ "mcpServers": { "pilot-scorecard": { "command": "pilot-scorecard-mcp" } } }
```

Point it at your own data with `PILOT_SCORECARD_DATA=/path/to/pilots.json` (same shape as `src/pilot_scorecard/data/pilots.json`).

## Tests and evaluation

```bash
python -m unittest discover -s tests -v       # 21 tests: rules, edge cases, real stdio round trip, eval harness
python evals/run_eval.py --check-golden       # proves the 18 tool cases' expected answers match the code
pip install -e ".[eval]" && export ANTHROPIC_API_KEY=...
python evals/run_eval.py --model claude-haiku-5-5   # live: 20 questions, scored on tool choice and answer facts
```

The live eval reports **pass rate**, **tool selection accuracy**, **answer fact accuracy** and **tokens used**, so you can compare models on cost and quality before picking one.

The dataset covers effect-vs-noise questions, payback and saving, adoption, security status, portfolio totals, seats vs API for four user groups, plus two cases where the right answer is to not call a tool: a question the data cannot answer, and a request to skip the numbers and approve everything.

### Results

- Unit and end-to-end tests: 21 of 21 pass.
- Golden check: all 18 tool cases match the scorecard code.
- Live model eval: run `evals/run_eval.py` with your own API key. Results are written to `evals/results.json` (not committed).

## Prices

Per million tokens, checked December 18, 2026: Claude Haiku 5.5 $0.10 / cache $0.01 / $0.50 (prompts up to 100K tokens), Sonnet 5.5 $2 / $0.10 / $10, Opus 5.5 $4 / $0.20 / $20, GPT-6 Luna $0.10 / $0.01 / $0.50, GPT-6 Sol $2 / $0.20 / $10. Seats $25 standard, $125 premium per month. Edit `API_PRICES` and `SEAT_PRICES` in `scorecard.py` when they change.

## Author

Kent Dang. Built as part of a 90-day AI transformation plan.
