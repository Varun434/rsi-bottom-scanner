"""RSI double / triple bottom detection.

How a pattern is defined (all numbers come from config.yaml):

  Bottom 1  -> RSI swing low, in the "bottom zone" (e.g. below 35)
  Bounce    -> RSI rises at least `min_bounce` points  (this peak = neckline)
  Bottom 2  -> another swing low close to Bottom 1 (within tolerances)
  [Bottom 3 -> for a triple bottom, one more bounce + low]

  FORMING   = last bottom confirmed as a swing low and RSI turning up,
              neckline not broken yet  (early warning)
  CONFIRMED = RSI closes above the neckline  (stronger signal)

"Latest" = the event happened within the last `recent_bars` candles.
Every event is dated at the first candle where it could actually be known,
so the same code is safe to use for back-testing (no look-ahead).
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict

import numpy as np
import pandas as pd

from .indicators import pivot_lows


@dataclass
class Signal:
    timeframe: str
    pattern: str                 # "Double Bottom" | "Triple Bottom"
    status: str                  # "Forming" | "Confirmed"
    event_index: int
    event_date: str
    bottoms: list = field(default_factory=list)   # [{date, rsi, low}]
    neckline: float = 0.0
    rsi_now: float = 0.0
    close: float = 0.0
    divergence: bool = False
    volume_ok: bool = False
    higher_low: bool = False
    rise_pct: float = 0.0          # % price is above the last bottom's low
    score: int = 0
    symbol: str = ""
    name: str = ""
    industry: str = ""
    mtf: list = field(default_factory=list)

    @property
    def key(self) -> str:
        last = self.bottoms[-1]["date"] if self.bottoms else self.event_date
        return f"{self.symbol}|{self.timeframe}|{self.pattern}|{self.status}|{last}"

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d


def _levels_ok(vals: list[float], p: dict) -> bool:
    lo, hi = min(vals), max(vals)
    zone = p["bottom_zone"]
    if lo > zone or hi > zone + p["max_zone_excess"]:
        return False
    first, last = vals[0], vals[-1]
    if last - first < -p["lower_tolerance"] or last - first > p["higher_tolerance"]:
        return False
    # triple bottoms: all three lows must sit inside a narrow band
    if len(vals) == 3 and hi - lo > p.get("triple_band", 6):
        return False
    return True


def _neck(r: np.ndarray, a: int, b: int) -> tuple[int, float] | None:
    seg = r[a + 1:b]
    if len(seg) == 0 or np.isnan(seg).any():
        return None
    j = int(np.argmax(seg))
    return a + 1 + j, float(seg[j])


def _match(r: np.ndarray, idx: list[int], p: dict) -> tuple[float, int] | None:
    """Check bottoms at idx (2 or 3 swing lows). Returns (neckline, neck_index)."""
    vals = [float(r[i]) for i in idx]
    if not _levels_ok(vals, p):
        return None
    necks = []
    for a, b in zip(idx, idx[1:]):
        gap = b - a
        if gap < p["min_gap"] or gap > p["max_gap"]:
            return None
        nk = _neck(r, a, b)
        if nk is None:
            return None
        ni, nv = nk
        if nv - max(r[a], r[b]) < p["min_bounce"]:
            return None
        # nothing between the bottoms may dip below the lowest bottom
        if np.nanmin(r[a + 1:b]) < min(vals):
            return None
        necks.append((nv, ni))
    nv, ni = max(necks)          # break of the highest neck = confirmation
    return nv, ni


def _extras(df: pd.DataFrame, idx: list[int], r: np.ndarray, ex: dict) -> tuple[bool, bool]:
    n = len(df)
    lows = df["Low"].to_numpy(dtype=float)
    vols = df["Volume"].to_numpy(dtype=float)

    def low_near(i):
        return np.nanmin(lows[max(0, i - 1):min(n, i + 2)])

    first, last = idx[0], idx[-1]
    div = bool(ex.get("divergence", True) and low_near(last) < low_near(first) and r[last] > r[first])

    vol_ok = False
    if ex.get("volume_check", True):
        base = vols[max(0, last - 20):last]
        near = vols[max(0, last - 1):min(n, last + 2)]
        if len(base) >= 5 and np.nanmean(base) > 0:
            vol_ok = bool(np.nanmean(near) >= ex.get("volume_ratio", 1.2) * np.nanmean(base))
    return div, vol_ok


def _score(sig: Signal, p: dict) -> int:
    s = 60 if sig.pattern == "Triple Bottom" else 50
    if sig.status == "Confirmed":
        s += 15
    if sig.higher_low:
        s += 5
    if sig.divergence:
        s += 15
    if sig.volume_ok:
        s += 10
    depth = p["bottom_zone"] - min(b["rsi"] for b in sig.bottoms)
    s += int(max(0, min(10, depth / 2)))
    return s


def find_patterns(df: pd.DataFrame, rsi_series: pd.Series, timeframe: str, p: dict,
                  ex: dict | None = None, latest_only: bool = True) -> list[Signal]:
    """Find RSI double/triple bottoms.

    latest_only=True  -> only signals whose event is within the last `recent_bars`
                         candles (what the daily scan uses)
    latest_only=False -> every historical event (used by the back-tester)
    """
    ex = ex or {}
    r = rsi_series.to_numpy(dtype=float)
    n = len(r)
    if n < 30:
        return []
    L, R = p["pivot_left"], p["pivot_right"]
    recent = p["recent_bars"]
    piv = pivot_lows(r, L, R)

    b2_min = 0
    if latest_only:
        # the last bottom must be recent enough to produce an event in the
        # last `recent` candles; earlier bottoms can sit 2*max_gap before it
        b2_min = n - recent - p.get("max_confirm_bars", p["max_gap"]) - R
        piv = [i for i in piv if i >= b2_min - 2 * p["max_gap"]]

    dates = df.index
    closes = df["Close"].to_numpy(dtype=float)
    lows = df["Low"].to_numpy(dtype=float)
    signals: list[Signal] = []

    for k, b2 in enumerate(piv):
        if b2 < b2_min:
            continue
        earlier = [i for i in piv[:k] if b2 - i <= 2 * p["max_gap"]]
        found = None
        # prefer triple bottoms
        for b1 in reversed(earlier):
            for b0 in reversed([i for i in earlier if i < b1]):
                m = _match(r, [b0, b1, b2], p)
                if m:
                    found = ("Triple Bottom", [b0, b1, b2], m)
                    break
            if found:
                break
        if not found:
            for b1 in reversed(earlier):
                m = _match(r, [b1, b2], p)
                if m:
                    found = ("Double Bottom", [b1, b2], m)
                    break
        if not found:
            continue

        pattern, idx, (neck, _ni) = found
        known = b2 + R
        if known >= n or not r[known] > r[b2]:
            continue
        floor = min(r[i] for i in idx) - p["lower_tolerance"]

        # walk forward: find neckline break, or failure (new low below the floor)
        confirm_at = None
        failed_at = None
        for c in range(b2 + 1, min(n, b2 + p.get("max_confirm_bars", p["max_gap"]) + 1)):
            if r[c] < floor:
                failed_at = c
                break
            if r[c] > neck:
                confirm_at = max(c, known)
                break

        div, vol_ok = _extras(df, idx, r, ex)
        bottoms = [{"date": dates[i].strftime("%Y-%m-%d"), "rsi": round(float(r[i]), 2),
                    "low": round(float(lows[i]), 2)} for i in idx]

        def make(status: str, at: int) -> Signal | None:
            ref = n - 1 if latest_only else at      # live: today's values
            rise = 100 * (closes[ref] / lows[idx[-1]] - 1)
            if rise > p.get("max_rise_pct", 1e9):    # price already moved too far
                return None
            s = Signal(timeframe=timeframe, pattern=pattern, status=status, event_index=at,
                       event_date=dates[at].strftime("%Y-%m-%d"), bottoms=bottoms,
                       neckline=round(neck, 2), rsi_now=round(float(r[ref]), 2),
                       close=round(float(closes[ref]), 2), divergence=div, volume_ok=vol_ok,
                       higher_low=bool(r[idx[-1]] > r[idx[0]] + 1),
                       rise_pct=round(float(rise), 1))
            s.score = _score(s, p)
            return s

        forming_valid = failed_at is None or failed_at > known
        if latest_only:
            last = n - 1
            if confirm_at is not None and confirm_at >= last - recent + 1:
                _add(signals, make("Confirmed", confirm_at))
            elif (confirm_at is None and failed_at is None and known >= last - recent + 1
                  and r[last] > r[b2]):
                _add(signals, make("Forming", known))
        else:
            if forming_valid and (confirm_at is None or confirm_at > known):
                _add(signals, make("Forming", known))
            if confirm_at is not None:
                _add(signals, make("Confirmed", confirm_at))

    # one signal per (pattern-status) for live use: keep the most recent / best
    if latest_only and signals:
        signals.sort(key=lambda s: (s.event_index, s.score), reverse=True)
        best = {}
        for s in signals:
            best.setdefault(s.status, s)
        signals = list(best.values())
    return signals


def _add(lst: list, sig) -> None:
    if sig is not None:
        lst.append(sig)


def apply_multi_timeframe(signals: list[Signal], bonus: int = 15) -> None:
    """Mark stocks that signal on 2+ timeframes and raise their score."""
    by_sym: dict[str, set] = {}
    for s in signals:
        by_sym.setdefault(s.symbol, set()).add(s.timeframe)
    for s in signals:
        tfs = sorted(by_sym[s.symbol])
        if len(tfs) > 1:
            s.mtf = tfs
            s.score += bonus
