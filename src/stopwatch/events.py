"""Official release calendar -> exact UTC instants, plus 'twin day' placebo instants.

Release dates come from the BLS archive lists (see SOURCES.md). The clock time is 08:30 in
US Eastern time; the time-zone database (not hand arithmetic) turns it into UTC, so daylight
saving is handled.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from importlib import resources
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

ET = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class Event:
    series: str
    ref_period: str
    release_date: date
    time_et: time
    status: str  # "released" | "scheduled"
    source_url: str


@dataclass(frozen=True)
class Instant:
    id: str
    kind: str  # "event" | "placebo"
    event_index: int
    series: str
    ts: pd.Timestamp  # UTC, ns

    @property
    def utc_day(self) -> date:
        return self.ts.date()


def load_events(path: Path | None = None, include_scheduled: bool = False) -> list[Event]:
    if path is None:
        text = resources.files("stopwatch").joinpath("data/bls_events.csv").read_text("utf-8")
        rows = list(csv.DictReader(text.splitlines()))
    else:
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        if r["status"] != "released" and not include_scheduled:
            continue
        hh, mm = r["time_et"].split(":")
        out.append(
            Event(
                r["series"],
                r["ref_period"],
                date.fromisoformat(r["release_date"]),
                time(int(hh), int(mm)),
                r["status"],
                r["source_url"],
            )
        )
    return sorted(out, key=lambda e: (e.release_date, e.series))


def instant_utc(day: date, t: time) -> pd.Timestamp:
    """Wall-clock Eastern time on `day` -> UTC timestamp (ns)."""
    local = datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=ET)
    return pd.Timestamp(local).tz_convert("UTC").as_unit("ns")


def build_instants(events: list[Event], weeks: tuple[int, ...], as_of: date) -> list[Instant]:
    """One event instant per release + 'twin' instants: same weekday, same clock time, `weeks`
    weeks away. Twins that land on another release day, or on/after `as_of`, are skipped."""
    release_days = {e.release_date for e in events}
    out: list[Instant] = []
    for i, e in enumerate(events):
        tag = f"{e.series}-{e.release_date.isoformat()}"
        out.append(
            Instant(f"{tag}-event", "event", i, e.series, instant_utc(e.release_date, e.time_et))
        )
        for w in weeks:
            d = e.release_date + timedelta(weeks=w)
            if d in release_days or d >= as_of:
                continue
            out.append(
                Instant(f"{tag}-twin{w:+d}", "placebo", i, e.series, instant_utc(d, e.time_et))
            )
    return out


_EMBARGO = re.compile(
    r"embargoed\s+until\s+(\d{1,2}:\d{2})\s*([ap])\.m\.\s*\(ET\)\s+\w+,?\s+"
    r"([A-Za-z]+)\s+(\d{1,2}),\s+(\d{4})",
    re.IGNORECASE,
)


def parse_embargo(text: str) -> tuple[date, time] | None:
    """Find 'embargoed until 8:30 a.m. (ET) Tuesday, May 12, 2026' in a BLS release page."""
    m = _EMBARGO.search(re.sub(r"\s+", " ", text))
    if not m:
        return None
    hm, ap, month, day, year = m.groups()
    h, mi = map(int, hm.split(":"))
    h = h % 12 + (12 if ap.lower() == "p" else 0)
    d = datetime.strptime(f"{month} {day} {year}", "%B %d %Y").date()
    return d, time(h, mi)


def verify_event_source(event: Event, session) -> tuple[bool | None, str]:
    """Open the event's official page and compare the embargo line with our table.
    Returns (True/False, note) or (None, note) when the page cannot be read."""
    try:
        r = session.get(
            event.source_url,
            timeout=30,
            headers={"User-Agent": "stopwatch-research (event date verification)"},
        )
    except OSError as exc:  # requests' errors derive from OSError; reported, not hidden
        return None, f"fetch failed: {exc}"
    if not r.ok:
        return None, f"HTTP {r.status_code}"
    found = parse_embargo(r.text)
    if found is None:
        return None, "no embargo line found"
    ok = found == (event.release_date, event.time_et)
    return ok, f"page says {found[0]} {found[1]}"
