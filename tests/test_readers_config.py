from datetime import date

import pandas as pd
import pytest
from conftest import OFFICIAL_AGGTRADE_ROW, agg_rows, make_zip

from stopwatch.config import daily_path
from stopwatch.readers import iter_aggtrade_chunks, to_utc


def test_daily_path_matches_official_pattern():
    assert daily_path("btcusdt", date(2026, 3, 6)) == (
        "data/spot/daily/aggTrades/BTCUSDT/BTCUSDT-aggTrades-2026-03-06.zip"
    )


def test_official_readme_row_parses_as_microseconds(tmp_path):
    z = make_zip(tmp_path / "a.zip", OFFICIAL_AGGTRADE_ROW + "\n")
    df = next(iter_aggtrade_chunks(z, date(2025, 1, 1)))
    assert df.loc[0, "ts"] == pd.Timestamp("2025-01-01 00:00:00.010866", tz="UTC")
    assert df.loc[0, "price"] == 0.2 and df.loc[0, "qty"] == 50.0
    assert not bool(df.loc[0, "buyer_is_maker"])


def test_header_row_is_detected_and_skipped(tmp_path):
    header = "a,p,q,f,l,T,m,M\n"
    z = make_zip(tmp_path / "a.zip", header + OFFICIAL_AGGTRADE_ROW + "\n")
    df = next(iter_aggtrade_chunks(z, date(2025, 1, 1)))
    assert len(df) == 1


def test_milliseconds_and_microseconds_both_work():
    ms = to_utc(pd.Series([1_735_689_600_010]))
    us = to_utc(pd.Series([1_735_689_600_010_000]))
    assert ms.iloc[0] == us.iloc[0]


def test_timestamps_outside_the_file_day_are_refused(tmp_path):
    z = make_zip(tmp_path / "a.zip", OFFICIAL_AGGTRADE_ROW + "\n")
    with pytest.raises(ValueError, match="not inside UTC day"):
        list(iter_aggtrade_chunks(z, date(2025, 1, 2)))


def test_bad_boolean_is_refused(tmp_path):
    z = make_zip(tmp_path / "a.zip", "0,1.0,1.0,0,0,1735689600010866,maybe,True\n")
    with pytest.raises(ValueError, match="true/false"):
        list(iter_aggtrade_chunks(z, date(2025, 1, 1)))


def test_maker_flag_true_means_buyer_is_maker(tmp_path):
    z = make_zip(tmp_path / "a.zip", agg_rows([(1, 1.0, 1.0, 1_735_689_600_000_000, True)]))
    df = next(iter_aggtrade_chunks(z, date(2025, 1, 1)))
    assert bool(df.loc[0, "buyer_is_maker"]) is True
