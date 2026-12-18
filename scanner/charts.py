"""Chart image: price on top, RSI below, bottoms + neckline marked."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

BARS_SHOWN = {"daily": 120, "weekly": 104, "monthly": 72}


def make_chart(df: pd.DataFrame, rsi: pd.Series, sig, out_path: Path, p: dict) -> Path:
    n = BARS_SHOWN.get(sig.timeframe, 120)
    d = df.tail(n)
    r = rsi.tail(n)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 6), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    fig.patch.set_facecolor("white")

    ax1.plot(d.index, d["Close"], color="#1f2937", lw=1.4)
    ax1.set_ylabel("Price (Rs)")
    ax1.grid(alpha=0.25)
    title = f"{sig.symbol}  |  {sig.timeframe.title()}  |  RSI {sig.pattern} - {sig.status}"
    if sig.divergence:
        title += "  |  Bullish divergence"
    ax1.set_title(title, fontsize=11, fontweight="bold", loc="left")

    ax2.plot(r.index, r, color="#7c3aed", lw=1.4)
    ax2.axhline(p["bottom_zone"], color="#dc2626", ls="--", lw=0.9, alpha=0.7)
    ax2.axhline(70, color="#9ca3af", ls=":", lw=0.8)
    ax2.axhline(30, color="#9ca3af", ls=":", lw=0.8)
    ax2.axhline(sig.neckline, color="#16a34a", ls="--", lw=1.0)
    ax2.text(r.index[-1], sig.neckline + 2, f"neckline {sig.neckline:.1f}",
             color="#16a34a", fontsize=8, ha="right")
    ax2.text(r.index[0], p["bottom_zone"] - 6, f" bottom zone < {p['bottom_zone']}",
             color="#dc2626", fontsize=8, alpha=0.8)
    ax2.set_ylim(0, 100)
    ax2.set_ylabel(f"RSI({p.get('period', 14)})")
    ax2.grid(alpha=0.25)

    for b in sig.bottoms:
        ts = pd.Timestamp(b["date"])
        if ts >= r.index[0]:
            ax2.scatter([ts], [b["rsi"]], color="#dc2626", zorder=5, s=36)
            ax2.annotate(f"{b['rsi']:.1f}", (ts, b["rsi"]), textcoords="offset points",
                         xytext=(0, -14), ha="center", fontsize=8, color="#dc2626")
            ax1.scatter([ts], [b["low"]], color="#dc2626", marker="^", zorder=5, s=36)

    fig.autofmt_xdate()
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=110)
    plt.close(fig)
    return out_path
