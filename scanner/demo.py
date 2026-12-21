"""Generated sample data so the whole pipeline can be tried without internet."""
from __future__ import annotations

import numpy as np
import pandas as pd


def _path(seed: int, n: int, tail: list[tuple[int, float]], start: float = 500.0) -> np.ndarray:
    """Random walk, then a scripted tail: list of (bars, total % move)."""
    rng = np.random.default_rng(seed)
    body = n - sum(b for b, _ in tail)
    rets = rng.normal(0.0004, 0.012, body)
    for bars, move in tail:
        step = (1 + move) ** (1 / bars) - 1
        rets = np.append(rets, step + rng.normal(0, 0.002, bars))
    return start * np.cumprod(1 + rets)


def make_df(close: np.ndarray, seed: int, end: str | None = None, base_vol: float = 4e5) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 99)
    n = len(close)
    idx = pd.bdate_range(end=end or pd.Timestamp.today().normalize(), periods=n)
    spread = np.abs(rng.normal(0, 0.006, n)) * close
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    vol = base_vol * np.exp(rng.normal(0, 0.3, n))
    vol[-12:] *= 1.6   # volume pick-up near the latest bottom
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)


# Scripted endings: fall, bounce, fall again (gentler), turn up
FORMING = [(10, -0.10), (6, 0.07), (10, -0.10), (2, 0.025)]
CONFIRMED = [(10, -0.10), (6, 0.07), (10, -0.10), (6, 0.08)]
TRIPLE = [(10, -0.10), (6, 0.07), (9, -0.09), (6, 0.07), (9, -0.09), (2, 0.025)]


def demo_universe():
    specs = [
        ("DEMOFORM", FORMING, 410.0),
        ("DEMOCONF", CONFIRMED, 820.0),
        ("DEMOTRIP", TRIPLE, 260.0),
        ("DEMORAND1", [], 900.0),
        ("DEMORAND2", [], 150.0),
    ]
    data, rows = {}, []
    for i, (sym, tail, start) in enumerate(specs):
        close = _path(3 if tail else i + 11, 2500, tail, start)
        close = close * (start / close[-1])      # end at a realistic price
        data[sym + ".NS"] = make_df(close, i)
        rows.append({"symbol": sym, "name": f"{sym} Ltd (sample)", "industry": "Demo", "ticker": sym + ".NS"})
    return pd.DataFrame(rows), data
