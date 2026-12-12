"""Tiny per-moment summaries: the only state the project must keep between runs (~2 KB each).

A summary holds the activity counts for every horizon (after and before the moment) and trades
per second for +-60 s. With these, charts and results can be rebuilt forever without
re-downloading the big daily files.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ATTRIBUTION

PER_SECOND_EDGES = np.arange(-60, 61, 1)  # 120 one-second bins: -60 s ... +59 s


def instant_metrics(df: pd.DataFrame, T: pd.Timestamp, horizons_ms) -> dict[str, np.ndarray]:
    """Activity after [T, T+h) and before [T-h, T) for every horizon h (milliseconds)."""
    n = len(horizons_ms)
    if df is None or df.empty:
        nan = np.full(n, np.nan)
        return {
            k: nan.copy()
            for k in ("trades", "volume", "move", "trades_pre", "volume_pre", "move_pre")
        }
    df = df.sort_values(["ts", "agg_id"], kind="stable")
    t = pd.DatetimeIndex(df["ts"]).asi8
    p = df["price"].to_numpy("float64")
    q = df["qty"].to_numpy("float64")
    cs = np.concatenate([[0.0], np.cumsum(q)])
    h = np.asarray(horizons_ms, dtype="int64") * 1_000_000
    T_ns = int(pd.Timestamp(T).value)

    i_T = int(np.searchsorted(t, T_ns, side="left"))  # first trade at/after T
    i_after = np.searchsorted(t, T_ns + h, side="left")  # first trade at/after T+h
    i_before = np.searchsorted(t, T_ns - h, side="left")  # first trade at/after T-h

    out = {
        "trades": (i_after - i_T).astype("float64"),
        "volume": cs[i_after] - cs[i_T],
        "trades_pre": (i_T - i_before).astype("float64"),
        "volume_pre": cs[i_T] - cs[i_before],
    }
    nan = np.full(n, np.nan)
    if i_T == 0:
        out["move"], out["move_pre"] = nan, nan.copy()
    else:
        p0 = p[i_T - 1]  # last trade strictly before T
        out["move"] = np.abs(np.log(p[i_after - 1] / p0)) * 1e4  # basis points
        mp = nan.copy()
        ok = i_before > 0
        mp[ok] = np.abs(np.log(p0 / p[i_before[ok] - 1])) * 1e4
        out["move_pre"] = mp
    return out


def summary_path(root: Path, symbol: str, instant_id: str) -> Path:
    return root / symbol.upper() / f"{instant_id}.json"


def summarize_instant(df: pd.DataFrame | None, ts: pd.Timestamp, horizons_ms) -> dict | None:
    """None if there are no trades in the window (a gap in the data is never turned into zeros)."""
    if df is None or df.empty:
        return None
    m = instant_metrics(df, ts, horizons_ms)
    t = (pd.DatetimeIndex(df["ts"]).asi8 - int(pd.Timestamp(ts).value)) / 1e9
    return {
        "horizons_ms": [int(h) for h in horizons_ms],
        "metrics": {k: [None if not np.isfinite(x) else float(x) for x in v] for k, v in m.items()},
        "per_second": np.histogram(t, bins=PER_SECOND_EDGES)[0].tolist(),
        "n_trades_window": len(df),
    }


def save_summary(root: Path, symbol: str, instant_id: str, summary: dict) -> Path:
    p = summary_path(root, symbol, instant_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "id": instant_id,
        "symbol": symbol.upper(),
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "license": ATTRIBUTION,
        **summary,
    }
    p.write_text(json.dumps(body, separators=(",", ":")))
    return p


def load_summary(root: Path, symbol: str, instant_id: str, horizons_ms) -> dict | None:
    """None if missing, or if it was built with different horizons (it would not line up)."""
    p = summary_path(root, symbol, instant_id)
    if not p.exists():
        return None
    d = json.loads(p.read_text())
    if d["horizons_ms"] != [int(h) for h in horizons_ms]:
        return None
    d["metrics"] = {
        k: np.array([np.nan if x is None else x for x in v], dtype=float)
        for k, v in d["metrics"].items()
    }
    return d
