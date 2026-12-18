"""Pure scorecard logic. No I/O here, so it is easy to test and reuse.

The rules match the "Pilot scorecard" tab of the companion Excel workbook:
- Baseline = median of the pre-pilot weeks.
- Noise band = noise_sd x sample standard deviation of the baseline weeks.
- A week counts only if it sits outside the band in the better direction.
- The effect is real once that happens for at least min_weeks weeks.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from statistics import median, stdev
from typing import Literal

Direction = Literal["Lower", "Higher"]

# USD per million tokens: (fresh input, cached input, output). Checked Dec 18, 2026.
API_PRICES: dict[str, tuple[float, float, float]] = {
    "claude-haiku-5-5": (0.10, 0.01, 0.50),   # prompts up to 100K tokens
    "claude-sonnet-5-5": (2.00, 0.10, 10.00),
    "claude-opus-5-5": (4.00, 0.20, 20.00),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "gpt-6-sol": (2.00, 0.20, 10.00),
}
SEAT_PRICES: dict[str, float] = {"standard": 25.0, "premium": 125.0}


@dataclass
class Settings:
    noise_sd: float = 2.0          # width of the noise band in standard deviations
    min_weeks: int = 3             # weeks beyond the band before an effect counts
    adoption_target: float = 0.6   # share of pilot users active weekly
    stop_after_weeks: int = 6      # weeks live with no effect before recommending Stop


@dataclass
class Pilot:
    name: str
    team: str
    metric: str
    better_when: Direction
    baseline: list[float]
    weekly: list[float] = field(default_factory=list)
    security: Literal["Approved", "Pending", "Not needed"] = "Pending"
    pilot_users: int = 0
    active_users: int = 0
    hours_saved_per_month: float = 0.0
    loaded_cost_per_hour: float = 0.0
    ai_cost_per_month: float = 0.0
    setup_cost: float = 0.0


def evaluate(p: Pilot, s: Settings | None = None) -> dict:
    s = s or Settings()
    if len(p.baseline) < 2:
        raise ValueError(f"{p.name}: need at least 2 baseline weeks to measure noise")
    base = median(p.baseline)
    band = s.noise_sd * stdev(p.baseline)
    current = median(p.weekly) if p.weekly else None
    if p.better_when == "Lower":
        beyond = sum(1 for v in p.weekly if v < base - band)
    else:
        beyond = sum(1 for v in p.weekly if v > base + band)
    real = beyond >= s.min_weeks
    adoption = p.active_users / p.pilot_users if p.pilot_users else 0.0
    value = p.hours_saved_per_month * p.loaded_cost_per_hour
    net = value - p.ai_cost_per_month
    payback = round(p.setup_cost / net, 2) if net > 0 else None

    if not real and len(p.weekly) >= s.stop_after_weeks:
        rec = "Stop"
    elif p.security not in ("Approved", "Not needed"):
        rec = "Hold: security"
    elif real and net > 0 and adoption >= s.adoption_target:
        rec = "Scale"
    elif real and net <= 0:
        rec = "Fix: cost"
    elif real:
        rec = "Fix: adoption"
    else:
        rec = "Running"

    return {
        "pilot": p.name,
        "team": p.team,
        "metric": p.metric,
        "better_when": p.better_when,
        "baseline_median": round(base, 2),
        "noise_band": round(band, 2),
        "current_median": None if current is None else round(current, 2),
        "change_pct": None if current is None or base == 0 else round((current - base) / base * 100, 1),
        "weeks_live": len(p.weekly),
        "weeks_beyond_noise": beyond,
        "effect_real": "Yes" if real else "Not yet",
        "adoption_pct": round(adoption * 100, 1),
        "value_per_month_usd": round(value, 2),
        "net_monthly_saving_usd": round(net, 2),
        "payback_months": payback,
        "security": p.security,
        "recommendation": rec,
    }


def seats_vs_api(people: int, model: str, fresh_input_m: float, cached_input_m: float,
                 output_m: float, seat_type: str = "standard") -> dict:
    """Monthly cost for a user group on seats vs pay-per-token API (token figures are per person per month, in millions)."""
    model = model.lower()
    seat_type = seat_type.lower()
    if model not in API_PRICES:
        raise ValueError(f"Unknown model '{model}'. Known: {', '.join(API_PRICES)}")
    if seat_type not in SEAT_PRICES:
        raise ValueError(f"Unknown seat type '{seat_type}'. Known: {', '.join(SEAT_PRICES)}")
    pin, pcache, pout = API_PRICES[model]
    api_pp = fresh_input_m * pin + cached_input_m * pcache + output_m * pout
    seat_pp = SEAT_PRICES[seat_type]
    cheaper = "API" if api_pp < seat_pp else "Seats"
    return {
        "model": model,
        "seat_type": seat_type,
        "people": people,
        "api_cost_per_person_usd": round(api_pp, 2),
        "seat_cost_per_person_usd": seat_pp,
        "cheaper_option": cheaper,
        "group_cost_cheaper_usd": round(people * min(api_pp, seat_pp), 2),
        "break_even_usage_multiple": None if api_pp == 0 else round(seat_pp / api_pp, 2),
    }


def to_dict(p: Pilot) -> dict:
    return asdict(p)
