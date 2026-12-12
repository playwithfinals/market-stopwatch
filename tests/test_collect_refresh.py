import json
import threading
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd
import pytest
from conftest import agg_rows, make_zip

import stopwatch.fetch as fetch_mod
from stopwatch.cli import main
from stopwatch.config import daily_path
from stopwatch.events import Event, build_instants
from stopwatch.fetch import sha256_file
from stopwatch.summaries import summary_path
from stopwatch.windows import collect


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "srv"
    root.mkdir()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def _publish_day(root, symbol, day, instant_ts, n_after):
    """TOY daily file: one quiet trade 30 s before the instant, then n_after quick trades."""
    base = int(instant_ts.value // 1000)
    rows = [(1, 100.0, 1.0, base - 30_000_000, False)]
    rows += [(2 + k, 100.0, 1.0, base + 100 * k, False) for k in range(n_after)]
    rel = daily_path(symbol, day)
    z = make_zip(root / rel, agg_rows(rows))
    (root / (rel + ".CHECKSUM")).write_text(f"{sha256_file(z)}  {z.name}\n")


def test_collect_summarizes_deletes_big_files_and_is_rerunnable(server, tmp_path):
    root, url = server
    ev = [Event("CPI", "x", date(2026, 3, 11), pd.Timestamp("08:30").time(), "released", "u")]
    ins = build_instants(ev, (), date(2026, 12, 1))
    _publish_day(root, "BTCUSDT", date(2026, 3, 11), ins[0].ts, n_after=7)
    stats = collect("BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0)
    assert stats["days_done"] == 1 and stats["summaries"] == 1
    p = summary_path(tmp_path / "s", "BTCUSDT", ins[0].id)
    assert json.loads(p.read_text())["metrics"]["trades"][-1] == 7
    assert not (
        tmp_path / "raw" / daily_path("BTCUSDT", date(2026, 3, 11))
    ).exists()  # big file gone
    again = collect("BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0)
    assert again["days_skipped"] == 1 and again["days_done"] == 0


def test_collect_max_days_caps_one_run_and_the_next_run_continues(server, tmp_path):
    root, url = server
    evs = [
        Event(
            "CPI", f"m{i}", date(2026, 3, 11 + 7 * i), pd.Timestamp("08:30").time(), "released", "u"
        )
        for i in range(3)
    ]
    ins = build_instants(evs, (), date(2026, 12, 1))
    for i in ins:
        _publish_day(root, "BTCUSDT", i.utc_day, i.ts, n_after=3)
    first = collect(
        "BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0, max_days=2
    )
    assert (first["days_done"], first["days_left"]) == (2, 1)
    second = collect(
        "BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0, max_days=2
    )
    assert (second["days_done"], second["days_skipped"]) == (1, 2)


def test_refresh_command_writes_results_and_status(tmp_path):
    """TOY summaries already on disk -> `refresh --skip-calendar` only has to analyze + report."""
    from test_cli_pipeline import _toy_summaries

    from stopwatch.events import load_events

    evs = [e for e in load_events() if date(2026, 8, 1) <= e.release_date <= date(2026, 11, 10)]
    ins = build_instants(evs, (-1, 1), date(2026, 12, 3))
    _toy_summaries(tmp_path, ins)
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
        str(tmp_path / "res"),
    ]
    assert main(args) == 0
    status = json.loads((tmp_path / "status.json").read_text())
    assert status["events_used"] == len(evs) and status["calendar"] == "skipped"
    md = (tmp_path / "res" / "results.md").read_text()
    assert "Last refresh:" in md and "Newest release in the table: 2026-11-10" in md


def test_empty_window_leaves_a_tombstone_so_the_day_is_not_downloaded_again(server, tmp_path):
    root, url = server
    ev = [Event("CPI", "x", date(2026, 3, 11), pd.Timestamp("08:30").time(), "released", "u")]
    ins = build_instants(ev, (), date(2026, 12, 1))
    # TOY day whose only trade is hours away from the release: the +-120 s window is empty
    base = int(ins[0].ts.value // 1000)
    rel = daily_path("BTCUSDT", date(2026, 3, 11))
    z = make_zip(root / rel, agg_rows([(1, 100.0, 1.0, base - 4 * 3_600_000_000, False)]))
    (root / (rel + ".CHECKSUM")).write_text(f"{sha256_file(z)}  {z.name}\n")
    first = collect("BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0)
    assert first["empty_windows"] == 1 and first["summaries"] == 0
    again = collect("BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url=url, pause_s=0)
    assert again["days_skipped"] == 1 and again["days_done"] == 0


def test_download_failures_are_counted_not_fatal(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch_mod.time, "sleep", lambda s: None)
    ev = [Event("CPI", "x", date(2026, 3, 11), pd.Timestamp("08:30").time(), "released", "u")]
    ins = build_instants(ev, (), date(2026, 12, 1))
    stats = collect(
        "BTCUSDT", ins, tmp_path / "raw", tmp_path / "s", base_url="http://127.0.0.1:9/", pause_s=0
    )  # nothing listens on port 9
    assert stats["days_failed"] == 1 and stats["days_done"] == 0


def test_results_md_has_plain_english_help_and_sanity_line(tmp_path):
    from test_cli_pipeline import _toy_summaries

    from stopwatch.events import load_events

    evs = [e for e in load_events() if date(2026, 8, 1) <= e.release_date <= date(2026, 11, 10)]
    ins = build_instants(evs, (-1, 1), date(2026, 12, 3))
    _toy_summaries(tmp_path, ins)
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
        str(tmp_path / "res"),
    ]
    assert main(args) == 0
    md = (tmp_path / "res" / "results.md").read_text()
    assert "How to read this" in md and "Sanity check:" in md and "false-alarm rate" in md
    assert "Binance Vision" in md and "CC BY-NC-SA 4.0" in md
    assert "Latest release in the data:" in md
    assert "shuffle test" in md.lower()
