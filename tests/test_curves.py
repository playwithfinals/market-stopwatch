import math
from datetime import date

import numpy as np
import pandas as pd

from stopwatch.config import Choices
from stopwatch.curves import detect, instant_metrics, ratio_curve, run_analysis
from stopwatch.events import Event, build_instants
from stopwatch.summaries import save_summary, summarize_instant
from stopwatch.windows import slice_day

T = pd.Timestamp("2026-03-06 13:30:00", tz="UTC").as_unit("ns")


def _df(offsets_ms, prices, qtys=None):
    """TOY trades at given millisecond offsets from T (test-only)."""
    n = len(offsets_ms)
    ts = [T + pd.Timedelta(milliseconds=o) for o in offsets_ms]
    return pd.DataFrame(
        {
            "agg_id": range(n),
            "price": prices,
            "qty": qtys or [1.0] * n,
            "ts": pd.DatetimeIndex(ts).as_unit("ns"),
            "buyer_is_maker": [False] * n,
        }
    )


def test_instant_metrics_hand_checked():
    df = _df([-3000, -5, 0, 1.5, 7], [100, 100, 101, 102, 103], [1, 2, 3, 4, 5])
    m = instant_metrics(df, T, [1, 2, 5, 10])
    assert m["trades"].tolist() == [1, 2, 2, 3]  # trades in [T, T+h)
    assert m["volume"].tolist() == [3, 7, 7, 12]
    assert np.allclose(m["move"], [abs(math.log(p / 100)) * 1e4 for p in (101, 102, 102, 103)])
    assert m["trades_pre"].tolist() == [0, 0, 1, 1]  # trades in [T-h, T)
    assert m["volume_pre"].tolist() == [0, 0, 2, 2]


def test_instant_with_no_data_is_all_nan():
    m = instant_metrics(pd.DataFrame(), T, [1, 2])
    assert np.isnan(m["trades"]).all()


def test_ratio_curve_identical_events_have_no_spread():
    E = np.array([[4.0, 8.0]] * 3)
    P = np.array([[2.0, 2.0]] * 3)
    c = ratio_curve(E, P, n_boot=50, seed=0)
    assert c["R"] == [2.0, 4.0] and c["lo"] == [2.0, 4.0] and c["hi"] == [2.0, 4.0]


def test_ratio_curve_zero_denominator_gives_none():
    c = ratio_curve(np.array([[1.0]]), np.array([[0.0]]), n_boot=10, seed=0)
    assert c["R"] == [None]


def test_detect_needs_a_run_of_persistence_horizons():
    hz = [1, 10, 100, 1000, 10000, 60000]
    assert detect([None, 0.9, 1.2, 1.3, 1.5, 0.8], hz, 3) == 100
    assert detect([None, 0.9, 1.2, 0.9, 1.5, 0.8], hz, 3) is None


def test_slice_day_keeps_only_the_window(tmp_path):
    from conftest import agg_rows, make_zip

    day = date(2026, 3, 6)
    base = int(pd.Timestamp("2026-03-06 13:30:00", tz="UTC").value // 1000)  # microseconds
    rows = [
        (1, 1.0, 1.0, base - 500_000_000, False),  # 500 s before: outside +-120 s
        (2, 1.0, 1.0, base - 60_000_000, False),  # 60 s before: inside
        (3, 1.0, 1.0, base + 1, True),  # 1 us after: inside
        (4, 1.0, 1.0, base + 119_000_000, False),  # inside
        (5, 1.0, 1.0, base + 121_000_000, False),
    ]  # outside
    z = make_zip(tmp_path / "d.zip", agg_rows(rows))
    inst = build_instants(
        [
            Event(
                "CPI", "x", day, pd.Timestamp(T).time().replace(hour=8, minute=30), "released", "u"
            )
        ],
        (),
        date(2026, 3, 7),
    )
    out = slice_day(z, day, inst, 120)
    assert out["CPI-2026-03-06-event"]["agg_id"].tolist() == [2, 3, 4]


def test_run_analysis_end_to_end_on_toy_summaries(tmp_path):
    """TOY: each release gets 5 trades in its first millisecond, each twin only 1."""
    ch = Choices(horizons_ms=(1, 10, 100), persistence=2, n_boot=50, n_perm=50)
    evs = [
        Event(
            "CPI",
            f"m{i}",
            date(2026, 3, 11) + pd.Timedelta(days=14 * i).to_pytimedelta(),
            pd.Timestamp("08:30").time(),
            "released",
            "u",
        )
        for i in range(3)
    ]
    inst = build_instants(evs, (-1,), date(2027, 1, 1))
    for i in inst:
        n_after = 5 if i.kind == "event" else 1
        off = [-30_000] + [k * 0.2 for k in range(n_after)]
        ts = [i.ts + pd.Timedelta(milliseconds=o) for o in off]
        df = pd.DataFrame(
            {
                "agg_id": range(len(ts)),
                "price": [100.0] * len(ts),
                "qty": [1.0] * len(ts),
                "ts": pd.DatetimeIndex(ts).as_unit("ns"),
                "buyer_is_maker": False,
            }
        )
        save_summary(tmp_path, "BTCUSDT", i.id, summarize_instant(df, i.ts, ch.horizons_ms))
    res = run_analysis(tmp_path, "BTCUSDT", evs, inst, ch)
    post = res["curves"]["all"]["post"]["trades"]
    assert res["meta"]["events_used"] == 3
    assert post["R"][0] == 5.0 and post["detect_ms"] == 1
    assert res["curves"]["all"]["pre"]["trades"]["false_alarm_share"] == 0.0
