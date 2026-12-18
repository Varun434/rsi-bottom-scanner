"""RSI and swing-low detection."""
from __future__ import annotations

import numpy as np
import pandas as pd


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Wilder's RSI - same formula TradingView / Zerodha Kite use."""
    c = close.to_numpy(dtype=float)
    out = np.full(len(c), np.nan)
    if len(c) <= period:
        return pd.Series(out, index=close.index)
    d = np.diff(c)
    gain, loss = np.clip(d, 0, None), np.clip(-d, 0, None)
    # seed = simple average of the first `period` changes, then Wilder smoothing
    ag, al = gain[:period].mean(), loss[:period].mean()

    def val(g, l):
        return 100.0 if l == 0 else 100 - 100 / (1 + g / l)

    out[period] = val(ag, al)
    for i in range(period, len(d)):
        ag = (ag * (period - 1) + gain[i]) / period
        al = (al * (period - 1) + loss[i]) / period
        out[i + 1] = val(ag, al)
    return pd.Series(out, index=close.index)


def pivot_lows(values: np.ndarray, left: int, right: int) -> list[int]:
    """Indexes i where values[i] is the lowest of values[i-left : i+right].

    A swing low at i only becomes *known* at bar i+right (no look-ahead).
    """
    n = len(values)
    out = []
    for i in range(left, n - right):
        v = values[i]
        if np.isnan(v):
            continue
        window = values[i - left:i + right + 1]
        if np.isnan(window).any():
            continue
        # strictly lower than the left side, lower-or-equal than the right side
        if v < window[:left].min() and v <= window[left + 1:].min():
            out.append(i)
    return out
