"""Static web dashboard (docs/index.html), hosted free on GitHub Pages."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
HISTORY = DOCS / "signals.json"
TEMPLATE = Path(__file__).resolve().parent / "dashboard_template.html"


def load_history() -> list[dict]:
    if HISTORY.exists():
        try:
            return json.loads(HISTORY.read_text())
        except json.JSONDecodeError:
            return []
    return []


def update(new_signals: list[dict], run_date: str, keep_days: int = 180,
           scan_stats: dict | None = None) -> Path:
    hist = load_history()
    seen = {h["key"] for h in hist}
    for s in new_signals:
        if s["key"] not in seen:
            hist.append({**s, "alert_date": run_date})
    cutoff = (date.today() - timedelta(days=keep_days)).isoformat()
    hist = [h for h in hist if h.get("alert_date", "") >= cutoff]
    hist.sort(key=lambda h: (h.get("alert_date", ""), h.get("score", 0)), reverse=True)

    DOCS.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps(hist, indent=1))

    # remove chart images no longer referenced
    charts_dir = DOCS / "charts"
    if charts_dir.exists():
        used = {h.get("chart") for h in hist if h.get("chart")}
        for f in charts_dir.glob("*.png"):
            if f"charts/{f.name}" not in used:
                f.unlink()

    meta = {"updated": run_date, **(scan_stats or {})}
    html = TEMPLATE.read_text()
    html = html.replace("/*__DATA__*/[]", json.dumps(hist)).replace("/*__META__*/{}", json.dumps(meta))
    out = DOCS / "index.html"
    out.write_text(html)
    return out
