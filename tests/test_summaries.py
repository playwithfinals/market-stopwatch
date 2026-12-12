import numpy as np
import pandas as pd

from stopwatch.summaries import load_summary, save_summary, summarize_instant

T = pd.Timestamp("2026-03-06 13:30:00", tz="UTC").as_unit("ns")
HZ = (1, 10, 100)


def _df(offsets_ms):
    ts = [T + pd.Timedelta(milliseconds=o) for o in offsets_ms]  # TOY trades
    return pd.DataFrame(
        {
            "agg_id": range(len(ts)),
            "price": [100.0 + k for k in range(len(ts))],
            "qty": [1.0] * len(ts),
            "ts": pd.DatetimeIndex(ts).as_unit("ns"),
            "buyer_is_maker": False,
        }
    )


def test_roundtrip_and_per_second_bins(tmp_path):
    s = summarize_instant(_df([-30_000, 0, 0.5, 2_500]), T, HZ)
    save_summary(tmp_path, "btcusdt", "X", s)
    back = load_summary(tmp_path, "BTCUSDT", "X", HZ)
    assert back["metrics"]["trades"].tolist() == [2, 2, 2]
    assert (
        back["per_second"][60] == 2 and back["per_second"][62] == 1 and back["per_second"][30] == 1
    )
    assert isinstance(back["metrics"]["move"], np.ndarray)
    assert "Binance Vision" in back["license"] and "CC BY-NC-SA 4.0" in back["license"]


def test_empty_window_gives_no_summary():
    assert summarize_instant(pd.DataFrame(), T, HZ) is None


def test_missing_or_mismatched_horizons_give_none(tmp_path):
    assert load_summary(tmp_path, "BTCUSDT", "nope", HZ) is None
    save_summary(tmp_path, "BTCUSDT", "X", summarize_instant(_df([-5, 0, 1]), T, HZ))
    assert load_summary(tmp_path, "BTCUSDT", "X", HZ) is not None
    assert load_summary(tmp_path, "BTCUSDT", "X", (1, 10)) is None  # different horizons
