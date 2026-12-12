import re
from datetime import date

import pandas as pd
from conftest import make_zip  # noqa: F401  (kept for symmetry with other tests)

from stopwatch.cli import main
from stopwatch.config import CHOICES
from stopwatch.events import build_instants, load_events
from stopwatch.summaries import save_summary, summarize_instant


def _toy_summaries(data_dir, instants, symbol="BTCUSDT"):
    """TOY: releases get 8 quick trades, twins 1. Test-only data to exercise the pipeline."""
    for i in instants:
        n_after = 8 if i.kind == "event" else 1
        off = [-30_000] + [k * 0.1 for k in range(n_after)]
        ts = [i.ts + pd.Timedelta(milliseconds=o) for o in off]
        df = pd.DataFrame(
            {
                "agg_id": range(len(ts)),
                "price": [100.0 + 0.01 * k for k in range(len(ts))],
                "qty": [1.0] * len(ts),
                "ts": pd.DatetimeIndex(ts).as_unit("ns"),
                "buyer_is_maker": False,
            }
        )
        save_summary(
            data_dir / "summaries",
            symbol,
            i.id,
            summarize_instant(df, i.ts, CHOICES.horizons_ms),
        )


def test_plan_prints_counts(capsys):
    main(["plan", "--start", "2026-11-06", "--end", "2026-11-10", "--as-of", "2026-12-03"])
    out = capsys.readouterr().out
    assert "2 releases" in out and "daily files" in out


def test_refresh_on_toy_summaries_writes_the_three_charts_and_results(tmp_path):
    evs = [e for e in load_events() if date(2026, 8, 1) <= e.release_date <= date(2026, 11, 10)]
    ins = build_instants(evs, (-1, 1), date(2026, 12, 3))
    _toy_summaries(tmp_path, ins)
    res_dir = tmp_path / "res"
    args = [
        "refresh",
        "--skip-calendar",
        "--start",
        "2026-08-01",
        "--end",
        "2026-11-10",
        "--as-of",
        "2026-12-03",
        "--data",
        str(tmp_path),
        "--results",
        str(res_dir),
    ]
    assert main(args) == 0
    for f in (
        "results.md",
        "results.json",
        "fig_one_day.png",
        "fig_average_day.png",
        "fig_stopwatch.png",
    ):
        assert (res_dir / f).exists(), f
    md = (res_dir / "results.md").read_text()
    assert "times as busy" in md or "No reaction" in md
    assert not re.search(r"\bnan\b", md.lower()) and "None" not in md


def test_refresh_with_nothing_collected_is_a_clear_message_not_a_crash(tmp_path, capsys):
    args = [
        "refresh",
        "--skip-calendar",
        "--max-days",
        "0",
        "--start",
        "2026-11-06",
        "--end",
        "2026-11-10",
        "--data",
        str(tmp_path),
        "--results",
        str(tmp_path / "res"),
    ]
    assert main(args) == 0
    assert "no usable releases yet" in capsys.readouterr().out
