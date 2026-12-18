"""MCP server exposing the pilot scorecard to AI agents (Claude Code, Claude Desktop, any MCP client).

Read-only tools answer questions. The one write tool, record_week, only appends a
weekly number; scale/stop decisions stay with a human.
"""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations

from . import store
from .scorecard import evaluate, seats_vs_api, API_PRICES

mcp = MCPServer(
    name="pilot-scorecard",
    instructions=(
        "Tools for judging AI pilots with numbers. Use evaluate_pilot to say whether a pilot's effect "
        "is real (beats normal weekly noise), portfolio_summary for all pilots, compare_seats_vs_api for "
        "license vs pay-per-token cost. Recommendations are advice; a human makes the final decision."
    ),
)
RO = ToolAnnotations(readOnlyHint=True, idempotentHint=True, openWorldHint=False)


@mcp.tool(annotations=RO)
def list_pilots() -> list[dict]:
    """List every pilot with its team, metric and number of weeks live."""
    pilots, _ = store.load()
    return [{"pilot": p.name, "team": p.team, "metric": p.metric, "weeks_live": len(p.weekly)} for p in pilots]


@mcp.tool(annotations=RO)
def evaluate_pilot(name: str) -> dict:
    """Evaluate one pilot: baseline median, noise band, weeks beyond noise, whether the effect is real,
    adoption, net monthly saving, payback in months and a recommended decision (Scale, Fix, Stop,
    Hold: security, Running). `name` may be a partial pilot name."""
    pilots, settings = store.load()
    return evaluate(store.find(pilots, name), settings)


@mcp.tool(annotations=RO)
def portfolio_summary() -> dict:
    """Evaluate all pilots and total the net monthly saving of pilots whose effect is real."""
    pilots, settings = store.load()
    rows = [evaluate(p, settings) for p in pilots]
    proven = [r for r in rows if r["effect_real"] == "Yes"]
    return {
        "pilots": rows,
        "proven_count": len(proven),
        "proven_net_monthly_saving_usd": round(sum(r["net_monthly_saving_usd"] for r in proven), 2),
        "settings": settings.__dict__,
    }


@mcp.tool(annotations=RO, description=(
    "Compare monthly cost of seats vs API for a user group. Token figures are millions per person "
    "per month; cached_input_m is input served from the prompt cache. model is one of: "
    + ", ".join(API_PRICES) + ". seat_type: standard or premium."))
def compare_seats_vs_api(people: int, model: str, fresh_input_m: float, cached_input_m: float,
                         output_m: float, seat_type: str = "standard") -> dict:
    return seats_vs_api(people, model, fresh_input_m, cached_input_m, output_m, seat_type)


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False))
def record_week(name: str, value: float) -> dict:
    """Append one new weekly value of the pilot's metric (after go-live), then return the updated evaluation."""
    if value < 0:
        raise ValueError("Weekly metric values cannot be negative")
    pilots, settings = store.load()
    p = store.find(pilots, name)
    p.weekly.append(float(value))
    store.save(pilots, settings)
    return evaluate(p, settings)


def main() -> None:
    mcp.run("stdio")


if __name__ == "__main__":
    main()
