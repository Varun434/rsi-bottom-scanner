"""Remember which alerts were already sent (so you don't get repeats)."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "sent_alerts.json"


def load() -> dict:
    if STATE.exists():
        try:
            return json.loads(STATE.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def save(state: dict, keep_days: int = 120) -> None:
    cutoff = (date.today() - timedelta(days=keep_days)).isoformat()
    state = {k: v for k, v in state.items() if v >= cutoff}
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True))


def is_new(state: dict, key: str, dedupe_days: int) -> bool:
    sent = state.get(key)
    if not sent:
        return True
    return sent < (date.today() - timedelta(days=dedupe_days)).isoformat()


def mark(state: dict, key: str) -> None:
    state[key] = date.today().isoformat()
