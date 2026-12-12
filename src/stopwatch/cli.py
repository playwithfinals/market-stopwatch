"""Command line. Everyday use:  refresh   (update calendar -> collect new data -> redo results).
Also: plan (what would be downloaded) and verify-events (re-check release dates)."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime
from pathlib import Path

import requests

from .config import CHOICES, daily_path
from .curves import run_analysis
from .events import build_instants, load_events, verify_event_source
from .events_update import events_csv_path, http_get, update_events
from .fetch import head_size
from .report import write_report
from .windows import collect, plan_days


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--symbol", default="BTCUSDT")
    p.add_argument("--start", type=_d, help="first release date to include (YYYY-MM-DD)")
    p.add_argument("--end", type=_d, help="last release date to include (YYYY-MM-DD)")
    p.add_argument(
        "--weeks",
        type=int,
        nargs="+",
        default=list(CHOICES.placebo_weeks),
        help="twin-day offsets in weeks, e.g. -1 1 (default) or -2 -1 1 2",
    )
    p.add_argument(
        "--include-scheduled",
        action="store_true",
        help="also use releases that are scheduled but not yet confirmed",
    )
    p.add_argument(
        "--as-of",
        type=_d,
        default=datetime.now(UTC).date(),
        help="twin days on/after this date are skipped (default: today, UTC)",
    )
    p.add_argument("--data", type=Path, default=Path("data"))


def _select(a):
    events = [
        e
        for e in load_events(include_scheduled=a.include_scheduled)
        if (a.start is None or e.release_date >= a.start)
        and (a.end is None or e.release_date <= a.end)
    ]
    return events, build_instants(events, tuple(a.weeks), a.as_of)


def _refresh(a) -> int:
    """The one command that keeps everything current. Every step can be re-run safely."""
    now = datetime.now(UTC)
    status: dict = {"last_refresh_utc": now.isoformat(timespec="seconds"), "calendar": "skipped"}
    if not a.skip_calendar:
        try:
            rep = update_events(events_csv_path(), http_get, now.date())
            status["calendar"] = "ok" if not rep.warnings else "ok-with-warnings"
            status.update(
                calendar_promoted=rep.promoted,
                calendar_warnings=rep.warnings,
            )
            print(
                f"calendar: {len(rep.promoted)} confirmed, "
                f"{rep.scheduled} upcoming; warnings: {rep.warnings or 'none'}"
            )
        except OSError as exc:
            status["calendar"] = f"failed: {exc}"
            print(f"calendar: could not update ({exc}); continuing with the saved calendar")
    events, instants = _select(a)
    status["newest_release_in_table"] = max(
        (e.release_date.isoformat() for e in events), default=None
    )
    stats = collect(a.symbol, instants, a.data / "raw", a.data / "summaries", max_days=a.max_days)
    status["collect"] = stats
    print("collect:", json.dumps(stats))
    res = run_analysis(a.data / "summaries", a.symbol, events, instants)
    status["events_used"] = res["meta"]["events_used"]
    if res["meta"]["events_used"] > 0:
        notes = "; ".join(w[:110] for w in status.get("calendar_warnings", [])[:2])
        note = (
            f"_Last refresh: {status['last_refresh_utc']} UTC. Newest release in the table: "
            f"{status['newest_release_in_table']}. Calendar update: {status['calendar']}"
            f"{' (' + notes + ')' if notes else ''}. "
            f"Days still to download: {stats['days_left']}._"
        )
        print(
            f"wrote {write_report(res, a.results, a.data / 'summaries', a.symbol, instants, note)}"
        )
    else:
        print("no usable releases yet (nothing collected). Run again, or see the README.")
    a.data.mkdir(parents=True, exist_ok=True)
    (a.data / "status.json").write_text(json.dumps(status, indent=2, default=str))
    if stats["days_failed"]:
        print(f"WARNING: {stats['days_failed']} daily file(s) failed; see messages above.")
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="stopwatch", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser(
        "refresh", help="EVERYDAY COMMAND: update calendar, collect new data, redo results"
    )
    _common(p)
    p.add_argument("--results", type=Path, default=Path("results"))
    p.add_argument(
        "--max-days",
        type=int,
        default=15,
        help="max daily files to download per run (the next run continues)",
    )
    p.add_argument("--skip-calendar", action="store_true")

    p = sub.add_parser("plan", help="list what would be downloaded (add --sizes for GB)")
    _common(p)
    p.add_argument("--sizes", action="store_true", help="ask the server for file sizes (HEAD)")

    p = sub.add_parser("verify-events", help="re-check release dates against the BLS pages")
    p.add_argument("--include-scheduled", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)

    if a.cmd == "refresh":
        return _refresh(a)
    elif a.cmd == "plan":
        events, instants = _select(a)
        days = plan_days(instants)
        print(
            f"{len(events)} releases, {len(instants)} moments (releases + twins), "
            f"{len(days)} daily files for {a.symbol.upper()}"
        )
        if a.sizes:
            total = 0
            with requests.Session() as s:
                for d in days:
                    n = head_size(daily_path(a.symbol, d), session=s)
                    total += n or 0
                    print(f"  {d}  {'missing' if n is None else f'{n / 1e6:,.1f} MB'}")
            print(
                f"total download: {total / 1e9:,.2f} GB (big files are deleted after summarizing)"
            )
    elif a.cmd == "verify-events":
        bad = 0
        with requests.Session() as s:
            for e in load_events(include_scheduled=a.include_scheduled):
                ok, note = verify_event_source(e, s)
                bad += ok is False
                print(
                    f"{'OK ' if ok else ('BAD' if ok is False else '?? ')} {e.series} "
                    f"{e.release_date} {note}"
                )
        return 1 if bad else 0
    return 0
