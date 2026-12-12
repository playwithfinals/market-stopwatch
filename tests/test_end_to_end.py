"""The real `refresh` command, start to finish, against a local server that stands in for the
Binance archive (TOY files: quiet trading everywhere, a burst after each release).
Run twice: the second run must do no downloads and give identical results."""

import json
import threading
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest
from conftest import agg_rows, make_zip

from stopwatch.cli import main
from stopwatch.config import daily_path
from stopwatch.events import build_instants, load_events
from stopwatch.fetch import sha256_file
from stopwatch.windows import collect


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture
def archive(tmp_path):
    root = tmp_path / "archive"
    root.mkdir()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield root, f"http://127.0.0.1:{httpd.server_address[1]}/"
    httpd.shutdown()


def test_refresh_end_to_end_is_idempotent(archive, tmp_path, monkeypatch, capsys):
    root, url = archive
    monkeypatch.setitem(collect.__kwdefaults__, "base_url", url)
    monkeypatch.setitem(collect.__kwdefaults__, "pause_s", 0)

    start, end, as_of = date(2026, 9, 1), date(2026, 10, 31), date(2026, 12, 3)
    evs = [e for e in load_events() if start <= e.release_date <= end]
    ins = build_instants(evs, (-1, 1), as_of)
    rng = np.random.default_rng(5)
    by_day: dict = {}
    for i in ins:
        by_day.setdefault(i.utc_day, []).append(i)
    for day, items in by_day.items():
        rows, aid = [], 0
        for i in items:
            base = int(i.ts.value // 1000)  # microseconds
            for off in rng.uniform(-100e6, 100e6, 400):  # quiet trading: ~2 trades per second
                aid += 1
                rows.append((aid, 100.0, 0.1, base + int(off), False))
            if i.kind == "event":  # burst starting 50 ms after the release
                for off in 50_000 + rng.exponential(300_000, 150):
                    aid += 1
                    rows.append((aid, 100.0, 0.1, base + int(off), False))
        rows.sort(key=lambda r: r[3])
        rows = [(k + 1, p, q, t, m) for k, (_, p, q, t, m) in enumerate(rows)]
        rel = daily_path("BTCUSDT", day)
        z = make_zip(root / rel, agg_rows(rows))
        (root / (rel + ".CHECKSUM")).write_text(f"{sha256_file(z)}  {z.name}\n")

    args = [
        "refresh",
        "--skip-calendar",
        "--start",
        str(start),
        "--end",
        str(end),
        "--as-of",
        str(as_of),
        "--data",
        str(tmp_path / "data"),
        "--results",
        str(tmp_path / "results"),
    ]
    assert main(args) == 0
    first = json.loads((tmp_path / "data" / "status.json").read_text())
    assert first["collect"]["days_done"] == len(by_day) and first["collect"]["days_failed"] == 0
    assert first["events_used"] == len(evs)
    res = tmp_path / "results"
    for f in (
        "results.md",
        "results.json",
        "fig_one_day.png",
        "fig_stopwatch.png",
        "fig_average_day.png",
    ):
        assert (res / f).exists(), f
    md = (res / "results.md").read_text()
    assert "wakes up" not in md and "first clearly above normal" in md
    assert not (
        tmp_path / "data" / "raw" / daily_path("BTCUSDT", next(iter(by_day)))
    ).exists()  # big files gone

    before = (res / "results.json").read_text()
    pdfs = {f.name: f.read_bytes() for f in res.glob("*.pdf")}
    assert len(pdfs) == 3
    capsys.readouterr()
    assert main(args) == 0
    second = json.loads((tmp_path / "data" / "status.json").read_text())
    assert second["collect"]["days_done"] == 0 and second["collect"]["days_skipped"] == len(by_day)
    assert (res / "results.json").read_text() == before  # same inputs, identical results
    assert {
        f.name: f.read_bytes() for f in res.glob("*.pdf")
    } == pdfs  # and identical chart files: no daily churn
