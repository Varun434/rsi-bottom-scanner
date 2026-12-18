import numpy as np
import pandas as pd
import yaml
from pathlib import Path

from scanner import demo, state
from scanner.filters import passes
from scanner.indicators import rsi, pivot_lows
from scanner.patterns import find_patterns

CFG = yaml.safe_load((Path(__file__).resolve().parent.parent / "config.yaml").read_text())
P = CFG["patterns"]["daily"]


def _df(tail, start=400.0):
    return demo.make_df(demo._path(3, 2500, tail, start) * 1.0, 1)


def test_rsi_wilder_reference():
    # classic Wilder example series (values from Wilder's book, RSI ~70.5 after 14 changes)
    closes = pd.Series([44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
                        45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64])
    r = rsi(closes, 14)
    assert abs(r.iloc[14] - 70.53) < 0.5
    assert r.iloc[:14].isna().all()
    assert ((r.dropna() >= 0) & (r.dropna() <= 100)).all()


def test_pivots_have_no_lookahead():
    v = np.array([5, 4, 3, 2, 3, 4, 5, 4, 3, 4, 5], dtype=float)
    assert pivot_lows(v, 3, 2) == [3, 8]   # index 9,10 not known yet


def test_forming_double_bottom_found():
    df = _df(demo.FORMING)
    sigs = find_patterns(df, rsi(df.Close), "daily", P, CFG["extras"])
    assert any(s.status == "Forming" and s.pattern in ("Double Bottom", "Triple Bottom") for s in sigs)


def test_confirmed_found():
    df = _df(demo.CONFIRMED)
    sigs = find_patterns(df, rsi(df.Close), "daily", P, CFG["extras"])
    assert any(s.status == "Confirmed" for s in sigs)
    s = [s for s in sigs if s.status == "Confirmed"][0]
    assert s.rsi_now > s.neckline


def test_triple_found():
    df = _df(demo.TRIPLE)
    sigs = find_patterns(df, rsi(df.Close), "daily", P, CFG["extras"])
    assert any(s.pattern == "Triple Bottom" for s in sigs)


def test_live_signals_match_history():
    """A signal seen 'live' on day t must also appear in the full-history scan
    with the same bottoms -> the back-test sees exactly what live would."""
    df = _df(demo.CONFIRMED)
    r_full = rsi(df.Close)
    hist = find_patterns(df, r_full, "daily", P, CFG["extras"], latest_only=False)
    hist_keys = {(s.status, tuple(b["date"] for b in s.bottoms)) for s in hist}
    checked = 0
    for t in range(len(df) - 400, len(df)):
        sub = df.iloc[:t + 1]
        for s in find_patterns(sub, rsi(sub.Close), "daily", P, CFG["extras"], latest_only=True):
            assert (s.status, tuple(b["date"] for b in s.bottoms)) in hist_keys
            checked += 1
    assert checked > 0


def test_filters():
    idx = pd.bdate_range("2026-01-01", periods=25)

    def mk(price, vol):
        return pd.DataFrame({"Open": price, "High": price, "Low": price, "Close": price, "Volume": vol}, index=idx)

    assert passes(mk(500.0, 5e5), CFG["filters"])[0]
    assert passes(mk(2500.0, 5e5), CFG["filters"])[1]["reason"] == "price too high"
    assert passes(mk(12.0, 5e6), CFG["filters"])[1]["reason"] == "penny stock"
    assert passes(mk(500.0, 5e4), CFG["filters"])[1]["reason"] == "low volume"
    assert passes(mk(25.0, 2e5), CFG["filters"])[1]["reason"] == "low traded value"


def test_dedupe():
    st = {}
    assert state.is_new(st, "X|daily", 30)
    state.mark(st, "X|daily")
    assert not state.is_new(st, "X|daily", 30)
