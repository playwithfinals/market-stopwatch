"""Can the stopwatch recover a reaction time we PLANT? (TOY data, code-logic test only.)

Quiet baseline trading everywhere; on release days a burst of trades begins exactly 50 ms after
the release. A trustworthy stopwatch should report a time near 50 ms, and report nothing when
no burst is planted.
"""

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd

from stopwatch.config import Choices
from stopwatch.curves import run_analysis
from stopwatch.events import Event, build_instants
from stopwatch.summaries import save_summary, summarize_instant

CH = Choices(n_boot=300, n_perm=300, n_null_sims=40, n_boot_null=80, persistence=3)


def _world(tmp_path, planted: bool, seed: int):
    rng = np.random.default_rng(seed)
    evs = [
        Event(
            "CPI",
            f"m{i}",
            date(2025, 2, 12) + timedelta(days=28 * i),
            pd.Timestamp("08:30").time(),
            "released",
            "u",
        )
        for i in range(30)
    ]
    inst = build_instants(evs, (-1, 1), date(2100, 1, 1))
    for i in inst:
        n_base = rng.poisson(8 * 120)  # ~8 trades per second in the +-60 s window
        off = list(rng.uniform(-60_000, 60_000, n_base))  # milliseconds
        if planted and i.kind == "event":
            off += list(50 + rng.exponential(300, 120))  # 120 extra trades, starting at +50 ms
        off = sorted(off)
        ts = [i.ts + pd.Timedelta(milliseconds=float(o)) for o in off]
        df = pd.DataFrame(
            {
                "agg_id": range(len(ts)),
                "price": 100 + np.cumsum(rng.normal(0, 0.001, len(ts))),
                "qty": rng.exponential(0.05, len(ts)),
                "ts": pd.DatetimeIndex(ts).as_unit("ns"),
                "buyer_is_maker": False,
            }
        )
        save_summary(tmp_path, "BTCUSDT", i.id, summarize_instant(df, i.ts, CH.horizons_ms))
    return evs, inst


def test_planted_reaction_is_found_near_the_true_time(tmp_path):
    evs, inst = _world(tmp_path, planted=True, seed=1)
    res = run_analysis(tmp_path, "BTCUSDT", evs, inst, CH)
    c = res["curves"]["all"]
    assert c["post"]["trades"]["detect_ms"] in (50, 100, 200)  # planted at 50 ms
    assert c["perm"]["trades"]["detect_ms"] in (50, 100, 200)  # the shuffle test agrees
    assert c["pre"]["trades"]["false_alarm_share"] <= 0.2  # nothing happens BEFORE the release
    assert c["null"]["trades"]["rate"] <= 0.25  # and it rarely cries wolf


def test_no_planted_reaction_means_no_detection(tmp_path):
    evs, inst = _world(tmp_path, planted=False, seed=2)
    res = run_analysis(tmp_path, "BTCUSDT", evs, inst, CH)
    c = res["curves"]["all"]
    assert c["post"]["trades"]["detect_ms"] is None
    assert c["perm"]["trades"]["detect_ms"] is None


def test_analysis_is_deterministic(tmp_path):
    """Same summaries in, byte-identical results out (fixed seeds everywhere)."""
    evs, inst = _world(tmp_path, planted=True, seed=3)
    a = json.dumps(run_analysis(tmp_path, "BTCUSDT", evs, inst, CH), sort_keys=True, default=str)
    b = json.dumps(run_analysis(tmp_path, "BTCUSDT", evs, inst, CH), sort_keys=True, default=str)
    assert a == b
