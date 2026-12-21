"""Daily scan: python -m scanner.run  [--dry-run] [--symbols TCS,INFY] [--demo]"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd
import yaml

from . import charts, dashboard, notify, state
from .data import download, timeframes
from .filters import passes
from .indicators import rsi as calc_rsi
from .patterns import apply_multi_timeframe, find_patterns
from .universe import get_universe

ROOT = Path(__file__).resolve().parent.parent
IST = timezone(timedelta(hours=5, minutes=30))
log = logging.getLogger("scanner")


def load_config(path: Path = ROOT / "config.yaml") -> dict:
    return yaml.safe_load(path.read_text())


def scan_stock(daily: pd.DataFrame, cfg: dict) -> tuple[list, dict]:
    """Return (signals, per-timeframe (df, rsi)) for one stock."""
    out, frames = [], {}
    period = cfg["rsi"]["period"]
    for tf, df in timeframes(daily).items():
        p = cfg["patterns"].get(tf, {})
        if not p.get("enabled", True) or len(df) < period + 20:
            continue
        r = calc_rsi(df["Close"], period)
        frames[tf] = (df, r)
        out += find_patterns(df, r, tf, p, cfg.get("extras", {}), latest_only=True)
    return out, frames


def wanted(sig, acfg: dict) -> bool:
    if sig.status == "Forming" and not acfg.get("forming", True):
        return False
    if sig.status == "Confirmed" and not acfg.get("confirmed", True):
        return False
    if sig.pattern == "Double Bottom" and not acfg.get("double_bottom", True):
        return False
    if sig.pattern == "Triple Bottom" and not acfg.get("triple_bottom", True):
        return False
    return sig.score >= acfg.get("min_score", 0)


def run(cfg: dict, data: dict[str, pd.DataFrame], meta: pd.DataFrame, dry_run: bool) -> list:
    run_date = datetime.now(IST).strftime("%Y-%m-%d")
    acfg = cfg.get("alerts", {})
    all_sigs, frames_by = [], {}
    for ticker, daily in data.items():
        sym = ticker.replace(".NS", "")
        try:
            sigs, frames = scan_stock(daily, cfg)
        except Exception as e:
            log.warning("%s: scan error %s", sym, e)
            continue
        row = meta[meta["ticker"] == ticker]
        for s in sigs:
            s.symbol = sym
            if not row.empty:
                s.name, s.industry = str(row.iloc[0]["name"]), str(row.iloc[0]["industry"])
        if sigs:
            frames_by[sym] = frames
        all_sigs += sigs

    if cfg.get("extras", {}).get("multi_timeframe", True):
        apply_multi_timeframe(all_sigs)
    all_sigs = [s for s in all_sigs if wanted(s, acfg)]

    st = state.load()
    new = [s for s in all_sigs if state.is_new(st, s.key, acfg.get("dedupe_days", 30))]
    new.sort(key=lambda s: s.score, reverse=True)
    log.info("Signals: %d found, %d new", len(all_sigs), len(new))

    # charts for the top signals
    records = []
    for i, s in enumerate(new):
        d = s.to_dict()
        if i < acfg.get("max_charts", 15) and s.symbol in frames_by and s.timeframe in frames_by[s.symbol]:
            df, r = frames_by[s.symbol][s.timeframe]
            name = f"{run_date}_{s.symbol}_{s.timeframe}_{s.status}.png".replace(" ", "")
            path = ROOT / "docs" / "charts" / name
            pcfg = {**cfg["patterns"][s.timeframe], "period": cfg["rsi"]["period"]}
            charts.make_chart(df, r, s, path, pcfg)
            d["chart"] = f"charts/{name}"
            d["_chart_path"] = str(path)
        records.append(d)

    if not dry_run:
        sent_ok = all([notify.send_text(msg) for msg in notify.build_messages(new, run_date)])
        for s, d in zip(new, records):
            if d.get("_chart_path"):
                notify.send_photo(Path(d["_chart_path"]), notify.format_signal(s))
        if sent_ok:
            for s in new:
                state.mark(st, s.key)
            state.save(st)
        else:
            log.error("Telegram summary could not be delivered - these signals "
                      "will be sent again on the next run")
    else:
        for msg in notify.build_messages(new, run_date):
            print(msg)

    if cfg.get("dashboard", {}).get("enabled", True):
        clean = [{k: v for k, v in d.items() if not k.startswith("_")} for d in records]
        dashboard.update(clean, run_date, cfg["dashboard"].get("keep_days", 180),
                         {"scanned": len(data)})
    return new


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="RSI double/triple bottom scanner")
    ap.add_argument("--dry-run", action="store_true", help="print alerts, don't send or save")
    ap.add_argument("--symbols", help="comma-separated NSE symbols to scan instead of the universe")
    ap.add_argument("--demo", action="store_true", help="use generated sample data (no internet)")
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config()

    if args.demo:
        from .demo import demo_universe
        meta, data = demo_universe()
    else:
        if args.symbols:
            syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
            meta = pd.DataFrame({"symbol": syms, "name": syms, "industry": "",
                                 "ticker": [s + ".NS" for s in syms]})
        else:
            meta = get_universe(cfg)
        dcfg = cfg.get("data", {})
        tickers = meta["ticker"].tolist()
        log.info("Step 1/2: checking price & liquidity for %d stocks", len(tickers))
        recent = download(tickers, "2mo", dcfg.get("batch_size", 80), dcfg.get("pause_seconds", 1))
        keep = []
        reasons: dict[str, int] = {}
        for t, df in recent.items():
            ok, info = passes(df, cfg["filters"])
            if ok:
                keep.append(t)
            else:
                reasons[info.get("reason", "?")] = reasons.get(info.get("reason", "?"), 0) + 1
        log.info("Kept %d stocks; skipped: %s", len(keep), reasons)
        log.info("Step 2/2: downloading %s history", dcfg.get("history_period", "10y"))
        data = download(keep, dcfg.get("history_period", "10y"),
                        dcfg.get("batch_size", 80), dcfg.get("pause_seconds", 1))

    run(cfg, data, meta, args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
