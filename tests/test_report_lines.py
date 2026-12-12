from stopwatch.report import baseline_line, headline, latest_line


def _res(r_post, r_pre, fa):
    return {
        "horizons_ms": [1, 10, 100, 1000, 10000],
        "meta": {"symbol": "BTCUSDT", "ref_horizon_1s_ms": 1000},
        "curves": {
            "all": {
                "post": {"trades": {"R": [None, 2.0, 3.0, r_post, 9.0], "detect_ms": 1000}},
                "pre": {"trades": {"R": [None, 1.0, 1.0, r_pre, 1.0], "false_alarm_share": fa}},
            }
        },
        "per_event": [
            {
                "series": "CPI",
                "date": "2025-02-12",
                "trades_event_1s": 100.0,
                "trades_twin_1s": 10.0,
                "ratio_1s": 10.0,
            },
            {
                "series": "EmploymentSituation",
                "date": "2026-11-06",
                "trades_event_1s": 60.0,
                "trades_twin_1s": 20.0,
                "ratio_1s": 3.0,
            },
        ],
    }


def test_latest_line_picks_the_newest_release_not_the_biggest():
    line = latest_line(_res(5.0, 2.0, 0.2))
    assert (
        "Jobs report on 2026-11-06" in line and "60 trades" in line and "3.0 times normal" in line
    )


def test_baseline_heads_up_appears_only_when_the_before_check_fails():
    line = baseline_line(_res(6.0, 2.0, 0.2))
    assert "2.0 times as busy" in line and "about 3.0 times busier" in line and "20%" in line
    assert baseline_line(_res(6.0, 2.0, 0.05)) == ""  # before-check is fine: no warning
    assert baseline_line(_res(6.0, 0.8, 0.30)) == ""  # nothing elevated before: no net-jump claim
    assert baseline_line(_res(None, 2.0, 0.30)) == ""  # missing numbers are never invented


def test_headline_still_reads_plainly():
    assert "5.0 times as busy" in headline(_res(5.0, 2.0, 0.2))
