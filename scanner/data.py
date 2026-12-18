"""Price data: download from Yahoo Finance (free) and resample."""
from __future__ import annotations

import logging
import time

import pandas as pd

log = logging.getLogger(__name__)

FIELDS = ["Open", "High", "Low", "Close", "Volume"]


def _split(raw: pd.DataFrame, tickers: list[str]) -> dict[str, pd.DataFrame]:
    """Turn a yfinance multi-ticker frame into {ticker: OHLCV frame}."""
    out: dict[str, pd.DataFrame] = {}
    if raw is None or raw.empty:
        return out
    if isinstance(raw.columns, pd.MultiIndex):
        lvl0 = set(raw.columns.get_level_values(0))
        for t in tickers:
            if t in lvl0:
                df = raw[t]
            elif t in set(raw.columns.get_level_values(1)):
                df = raw.xs(t, axis=1, level=1)
            else:
                continue
            df = df[[c for c in FIELDS if c in df.columns]].dropna(how="all")
            if not df.empty:
                out[t] = df
    elif len(tickers) == 1:
        df = raw[[c for c in FIELDS if c in raw.columns]].dropna(how="all")
        if not df.empty:
            out[tickers[0]] = df
    return out


def download(tickers: list[str], period: str, batch_size: int = 80,
             pause: float = 1.0) -> dict[str, pd.DataFrame]:
    import yfinance as yf  # imported here so tests can run without it

    result: dict[str, pd.DataFrame] = {}
    for i in range(0, len(tickers), batch_size):
        chunk = tickers[i:i + batch_size]
        for attempt in range(3):
            try:
                raw = yf.download(chunk, period=period, interval="1d", group_by="ticker",
                                  auto_adjust=True, threads=True, progress=False)
                result.update(_split(raw, chunk))
                break
            except Exception as e:
                log.warning("Batch %d failed (try %d): %s", i // batch_size, attempt + 1, e)
                time.sleep(3 * (attempt + 1))
        log.info("Downloaded %d/%d", min(i + batch_size, len(tickers)), len(tickers))
        time.sleep(pause)
    return result


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """rule: 'W' (weekly, weeks end Friday) or 'M' (monthly)."""
    rule = {"W": "W-FRI", "M": "ME"}[rule]
    agg = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    out = df.resample(rule).agg(agg).dropna(subset=["Close"])
    return out


def timeframes(daily: pd.DataFrame) -> dict[str, pd.DataFrame]:
    daily = daily.copy()
    daily.index = pd.to_datetime(daily.index).tz_localize(None)
    return {"daily": daily, "weekly": resample(daily, "W"), "monthly": resample(daily, "M")}
