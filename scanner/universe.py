"""Build the list of stocks to scan (NSE symbols -> Yahoo tickers)."""
from __future__ import annotations

import io
import logging
from pathlib import Path

import pandas as pd
import requests

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data" / "universe_cache.csv"
WATCHLIST = ROOT / "watchlist.txt"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "text/csv,*/*",
}

SOURCES = {
    "all_nse": "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
    "nifty500": "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv",
    "niftytotalmarket": "https://www.niftyindices.com/IndexConstituent/ind_niftytotalmarket_list.csv",
}
# If the first choice fails, try these in order.
FALLBACKS = {
    "all_nse": ["all_nse", "niftytotalmarket", "nifty500"],
    "niftytotalmarket": ["niftytotalmarket", "nifty500"],
    "nifty500": ["nifty500", "niftytotalmarket"],
}


def _download(url: str) -> pd.DataFrame:
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    df.columns = [c.strip() for c in df.columns]
    return df


def _normalise(df: pd.DataFrame) -> pd.DataFrame:
    """Return columns: symbol, name, industry (industry may be empty)."""
    cols = {c.lower().replace(" ", "_"): c for c in df.columns}
    sym = cols.get("symbol")
    name = cols.get("name_of_company") or cols.get("company_name")
    ind = cols.get("industry")
    out = pd.DataFrame({
        "symbol": df[sym].astype(str).str.strip(),
        "name": df[name].astype(str).str.strip() if name else "",
        "industry": df[ind].astype(str).str.strip() if ind else "",
    })
    # EQUITY_L has a SERIES column - keep only normal equity (EQ / BE)
    series = cols.get("series")
    if series:
        out = out[df[series].astype(str).str.strip().isin(["EQ", "BE"]).values]
    return out.drop_duplicates("symbol").reset_index(drop=True)


def load_watchlist() -> pd.DataFrame:
    syms = []
    if WATCHLIST.exists():
        for line in WATCHLIST.read_text().splitlines():
            line = line.split("#")[0].strip().upper()
            if line:
                syms.append(line.replace(".NS", ""))
    return pd.DataFrame({"symbol": syms, "name": syms, "industry": ""})


def get_universe(cfg: dict) -> pd.DataFrame:
    ucfg = cfg.get("universe", {})
    source = ucfg.get("source", "all_nse")

    if source == "watchlist":
        df = load_watchlist()
    else:
        df = None
        for key in FALLBACKS.get(source, [source]):
            try:
                df = _normalise(_download(SOURCES[key]))
                log.info("Universe: %d symbols from %s", len(df), key)
                CACHE.parent.mkdir(parents=True, exist_ok=True)
                df.to_csv(CACHE, index=False)
                break
            except Exception as e:  # network / format problems
                log.warning("Could not load %s list: %s", key, e)
        if df is None:
            if CACHE.exists():
                log.warning("Using cached universe list")
                df = pd.read_csv(CACHE).fillna("")
            else:
                raise RuntimeError("No stock list available (download failed, no cache).")

    sectors = [s.lower() for s in ucfg.get("sectors") or []]
    if sectors and "industry" in df and df["industry"].astype(bool).any():
        df = df[df["industry"].str.lower().isin(sectors)]
        log.info("After sector filter: %d symbols", len(df))

    df = df.copy()
    df["ticker"] = df["symbol"] + ".NS"
    return df.reset_index(drop=True)
