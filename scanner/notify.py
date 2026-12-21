"""Telegram alerts."""
from __future__ import annotations

import logging
import os
from pathlib import Path

import requests

log = logging.getLogger(__name__)

TF_SHORT = {"daily": "D", "weekly": "W", "monthly": "M"}


def _creds() -> tuple[str | None, str | None]:
    return os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")


def format_signal(s) -> str:
    icon = "🟢" if s.status == "Confirmed" else "🟡"
    fire = "🔥 " if s.mtf else ""
    lows = " / ".join(f"{b['rsi']:.1f}" for b in s.bottoms)
    lines = [
        f"{fire}{icon} <b>{s.symbol}</b> ₹{s.close:,.2f} · {s.timeframe.title()}",
        f"RSI {s.pattern} — {s.status} (score {s.score})",
        f"Lows {lows} · neckline {s.neckline:.1f} · RSI now {s.rsi_now:.1f}",
        f"Price {s.rise_pct:+.1f}% from bottom low",
    ]
    tags = []
    if s.divergence:
        tags.append("bullish divergence")
    if s.volume_ok:
        tags.append("volume up")
    if s.mtf:
        tags.append("also on " + ", ".join(t for t in s.mtf if t != s.timeframe))
    if tags:
        lines.append("✓ " + " · ".join(tags))
    lines.append(f'<a href="https://www.tradingview.com/chart/?symbol=NSE:{s.symbol}">Open chart</a>')
    return "\n".join(lines)


def build_messages(signals: list, run_date: str, limit: int = 3800) -> list[str]:
    if not signals:
        return [f"📊 RSI Bottom Scanner — {run_date}\nNo new signals today."]
    conf = sum(1 for s in signals if s.status == "Confirmed")
    head = (f"📊 <b>RSI Bottom Scanner — {run_date}</b>\n"
            f"{len(signals)} new signals · 🟢 {conf} confirmed · 🟡 {len(signals) - conf} forming\n")
    msgs, cur = [], head
    for s in signals:
        block = "\n" + format_signal(s) + "\n"
        if len(cur) + len(block) > limit:
            msgs.append(cur)
            cur = ""
        cur += block
    msgs.append(cur)
    return msgs


def send_text(text: str) -> bool:
    token, chat = _creds()
    if not token or not chat:
        log.info("Telegram not configured - message:\n%s", text)
        return False
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                      data={"chat_id": chat, "text": text, "parse_mode": "HTML",
                            "disable_web_page_preview": True})
    if not r.ok:
        log.error("Telegram error %s: %s", r.status_code, r.text[:300])
    return r.ok


def send_photo(path: Path, caption: str) -> bool:
    token, chat = _creds()
    if not token or not chat:
        return False
    with open(path, "rb") as f:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", timeout=60,
                          data={"chat_id": chat, "caption": caption[:1000], "parse_mode": "HTML"},
                          files={"photo": f})
    if not r.ok:
        log.error("Telegram photo error %s: %s", r.status_code, r.text[:300])
    return r.ok
