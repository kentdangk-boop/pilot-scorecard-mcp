"""Loads and saves pilots from a JSON file (path from PILOT_SCORECARD_DATA, else the bundled example)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .scorecard import Pilot, Settings

DEFAULT_PATH = Path(__file__).parent / "data" / "pilots.json"


def data_path() -> Path:
    return Path(os.environ.get("PILOT_SCORECARD_DATA", DEFAULT_PATH))


def load() -> tuple[list[Pilot], Settings]:
    raw = json.loads(data_path().read_text(encoding="utf-8"))
    return [Pilot(**p) for p in raw["pilots"]], Settings(**raw.get("settings", {}))


def save(pilots: list[Pilot], settings: Settings) -> None:
    from dataclasses import asdict
    path = data_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"settings": asdict(settings), "pilots": [asdict(p) for p in pilots]}, indent=2), encoding="utf-8")
    tmp.replace(path)


def find(pilots: list[Pilot], name: str) -> Pilot:
    key = name.strip().lower()
    for p in pilots:
        if p.name.lower() == key:
            return p
    matches = [p for p in pilots if key in p.name.lower()]
    if len(matches) == 1:
        return matches[0]
    names = ", ".join(p.name for p in pilots)
    raise ValueError(f"No single pilot matches '{name}'. Pilots: {names}")
