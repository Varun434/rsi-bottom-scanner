"""Price, penny-stock and liquidity filters."""
from __future__ import annotations

import pandas as pd


def passes(df: pd.DataFrame, fcfg: dict) -> tuple[bool, dict]:
    """Check one stock's recent daily data against the filters.

    Returns (ok, info) where info has last price and liquidity numbers.
    """
    w = int(fcfg.get("avg_window", 20))
    d = df.dropna(subset=["Close"]).tail(w)
    if len(d) < max(5, w // 2):
        return False, {"reason": "not enough data"}
    price = float(d["Close"].iloc[-1])
    avg_vol = float(d["Volume"].mean())
    avg_val = float((d["Close"] * d["Volume"]).mean())
    info = {"price": price, "avg_volume": avg_vol, "avg_traded_value": avg_val}

    if price >= fcfg.get("max_price", 2000):
        return False, {**info, "reason": "price too high"}
    if price < fcfg.get("min_price", 20):
        return False, {**info, "reason": "penny stock"}
    if avg_vol < fcfg.get("min_avg_volume", 100000):
        return False, {**info, "reason": "low volume"}
    if avg_val < fcfg.get("min_avg_traded_value", 1e7):
        return False, {**info, "reason": "low traded value"}
    return True, info
