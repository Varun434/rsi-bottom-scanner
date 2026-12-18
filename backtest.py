"""Back-test: how did past signals do?

Examples
  python backtest.py --demo                     # sample data, no internet
  python backtest.py --symbols TATASTEEL,SAIL   # specific stocks
  python backtest.py --universe nifty500 --limit 150

For every historical signal it measures the stock's return N candles later
(daily: 5/10/20 days, weekly: 4/8/13 weeks, monthly: 3/6/12 months) and
reports win rate and average return per timeframe / pattern / status.
Results are saved to reports/backtest_<date>.csv and .md
"""
from __future__ import annotations

import argparse
import logging
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from scanner.data import download, timeframes
from scanner.filters import passes
from scanner.indicators import rsi as calc_rsi
from scanner.patterns import find_patterns
from scanner.run import load_config
from scanner.universe import get_universe

ROOT = Path(__file__).resolve().parent
HORIZONS = {"daily": [5, 10, 20], "weekly": [4, 8, 13], "monthly": [3, 6, 12]}
log = logging.getLogger("backtest")


def events_for(sym: str, daily: pd.DataFrame, cfg: dict) -> list[dict]:
    rows = []
    for tf, df in timeframes(daily).items():
        p = cfg["patterns"].get(tf, {})
        if not p.get("enabled", True) or len(df) < 60:
            continue
        r = calc_rsi(df["Close"], cfg["rsi"]["period"])
        close = df["Close"].to_numpy(dtype=float)
        low = df["Low"].to_numpy(dtype=float)
        n = len(close)
        for s in find_patterns(df, r, tf, p, cfg.get("extras", {}), latest_only=False):
            i = s.event_index
            row = {"symbol": sym, "timeframe": tf, "pattern": s.pattern, "status": s.status,
                   "date": s.event_date, "entry": close[i], "divergence": s.divergence,
                   "volume_ok": s.volume_ok, "score": s.score}
            for h in HORIZONS[tf]:
                if i + h < n:
                    row[f"ret_{h}"] = close[i + h] / close[i] - 1
                    row[f"dd_{h}"] = low[i + 1:i + h + 1].min() / close[i] - 1
                else:
                    row[f"ret_{h}"] = np.nan
                    row[f"dd_{h}"] = np.nan
            rows.append(row)
    return rows


def summarise(ev: pd.DataFrame) -> pd.DataFrame:
    out = []
    for tf, hs in HORIZONS.items():
        sub_tf = ev[ev["timeframe"] == tf]
        if sub_tf.empty:
            continue
        groups = [("All", sub_tf)]
        for (pat, st), g in sub_tf.groupby(["pattern", "status"]):
            groups.append((f"{pat} · {st}", g))
        groups.append(("With divergence", sub_tf[sub_tf["divergence"]]))
        groups.append(("With volume up", sub_tf[sub_tf["volume_ok"]]))
        for label, g in groups:
            if g.empty:
                continue
            rec = {"timeframe": tf, "group": label, "signals": len(g)}
            for h in hs:
                r = g[f"ret_{h}"].dropna()
                rec[f"win%_{h}"] = round(100 * (r > 0).mean(), 1) if len(r) else np.nan
                rec[f"avg%_{h}"] = round(100 * r.mean(), 2) if len(r) else np.nan
                rec[f"worst_dd%_{h}"] = round(100 * g[f"dd_{h}"].dropna().median(), 2) if len(r) else np.nan
            out.append(rec)
    return pd.DataFrame(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--symbols")
    ap.add_argument("--universe", help="override config universe (all_nse / nifty500 / ...)")
    ap.add_argument("--limit", type=int, default=0, help="test only the first N stocks")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()

    if args.demo:
        from scanner.demo import demo_universe
        _, data = demo_universe()
    else:
        if args.symbols:
            tickers = [s.strip().upper() + ".NS" for s in args.symbols.split(",")]
        else:
            if args.universe:
                cfg["universe"]["source"] = args.universe
            tickers = get_universe(cfg)["ticker"].tolist()
        if args.limit:
            tickers = tickers[:args.limit]
        d = cfg["data"]
        data = download(tickers, d.get("history_period", "10y"), d["batch_size"], d["pause_seconds"])
        data = {t: df for t, df in data.items() if passes(df, cfg["filters"])[0]}

    rows = []
    for t, df in data.items():
        rows += events_for(t.replace(".NS", ""), df, cfg)
    if not rows:
        print("No historical signals found.")
        return 0
    ev = pd.DataFrame(rows)
    summary = summarise(ev)

    rep = ROOT / "reports"
    rep.mkdir(exist_ok=True)
    stamp = date.today().isoformat()
    ev.to_csv(rep / f"backtest_{stamp}_signals.csv", index=False)
    summary.to_csv(rep / f"backtest_{stamp}.csv", index=False)
    md = [f"# Back-test report — {stamp}", "",
          f"Stocks tested: {len(data)} · historical signals: {len(ev)}", "",
          "Win % +N = share of signals where the price was higher N candles later; "
          "Avg % = average return; Typical dip % = median deepest fall below the entry before then.", ""]
    for tf in HORIZONS:
        s = summary[summary["timeframe"] == tf].drop(columns="timeframe").dropna(axis=1, how="all")
        unit = {"daily": "d", "weekly": "w", "monthly": "m"}[tf]
        s.columns = [c.replace("win%_", "Win % +").replace("avg%_", "Avg % +")
                      .replace("worst_dd%_", "Typical dip % +") + (unit if "+" in c.replace("_", "+") and c != "signals" else "")
                     for c in s.columns]
        if not s.empty:
            md += [f"## {tf.title()}", "", s.to_markdown(index=False), ""]
    (rep / f"backtest_{stamp}.md").write_text("\n".join(md))
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
