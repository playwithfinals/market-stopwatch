"""Keep the release calendar current from the official BLS pages. If a page can't be read or looks
different, nothing is changed and a note is printed.

Two steps for each series (CPI, Employment Situation):
  1. a release that is due (its date has passed) is confirmed from its own official page, which
     must say "embargoed until 8:30 a.m. (ET) <that date>";
  2. upcoming dates and times are read from the official release-schedule page.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from .events import parse_embargo

SERIES = {
    "CPI": {"prefix": "cpi", "schedule": "https://www.bls.gov/schedule/news_release/cpi.htm"},
    "EmploymentSituation": {
        "prefix": "empsit",
        "schedule": "https://www.bls.gov/schedule/news_release/empsit.htm",
    },
}
HEADER = ["series", "ref_period", "release_date", "time_et", "status", "source_url"]
UA = {"User-Agent": "stopwatch-research (open-source hobby project; calendar check)"}


@dataclass
class UpdateReport:
    promoted: list[str] = field(default_factory=list)
    scheduled: int = 0
    warnings: list[str] = field(default_factory=list)


def _strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


_SCHED = re.compile(
    r"([A-Za-z]+ \d{4})\s+([A-Za-z]{3,9}\.? \d{1,2}, \d{4})\s+(\d{1,2}):(\d{2}) ([AP])M"
)


def parse_schedule(html: str) -> list[tuple[str, date, str]]:
    """Rows 'November 2026  Dec. 10, 2026  08:30 AM' -> (reference period, date, 'HH:MM' 24h)."""
    rows = []
    for ref, d, hh, mm, ap in _SCHED.findall(_strip_tags(html)):
        txt = d.replace(".", "").replace("Sept ", "Sep ")
        day = None
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                day = datetime.strptime(txt, fmt).date()
                break
            except ValueError:
                continue
        if day is None:
            continue
        h = int(hh) % 12 + (12 if ap == "P" else 0)
        rows.append((ref, day, f"{h:02d}:{mm}"))
    return rows


def _read(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write(path: Path, rows: list[dict]) -> bool:
    """Write only if the content changed (no noisy diffs). Returns True if it wrote."""
    rows = sorted(rows, key=lambda r: (r["release_date"], r["series"]))
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=HEADER, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    if path.exists() and path.read_text(encoding="utf-8") == buf.getvalue():
        return False
    path.write_text(buf.getvalue(), encoding="utf-8")
    return True


def update_events(csv_path: Path, get, today: date) -> UpdateReport:
    """`get(url) -> text` is injected (requests in real use, a fake in tests)."""
    rep = UpdateReport()
    rows = _read(csv_path)
    for series, cfg in SERIES.items():
        # 1) releases that are due: confirm each from its own official page
        due = [
            r
            for r in rows
            if r["series"] == series
            and r["status"] == "scheduled"
            and r["release_date"] <= today.isoformat()
        ]
        for row in due:
            d = date.fromisoformat(row["release_date"])
            url = f"https://www.bls.gov/news.release/archives/{cfg['prefix']}_{d:%m%d%Y}.htm"
            try:
                found = parse_embargo(get(url))
            except OSError as exc:
                rep.warnings.append(
                    f"{series} {d}: release page not readable yet ({exc}); will retry"
                )
                continue
            if found is None or found[0] != d:
                rep.warnings.append(f"{series} {d}: page does not confirm the date; skipped")
                continue
            row.update(status="released", time_et=found[1].strftime("%H:%M"), source_url=url)
            rep.promoted.append(f"{series} {d}")
        # 2) upcoming dates from the official schedule page
        try:
            all_rows = parse_schedule(get(cfg["schedule"]))
        except OSError as exc:
            rep.warnings.append(f"{series}: schedule page unreadable ({exc}); kept old schedule")
            continue
        if not all_rows:
            rep.warnings.append(
                f"{series}: schedule page not recognised (page changed?); kept old schedule"
            )
            continue
        upcoming = [(ref, d, t) for ref, d, t in all_rows if d > today]
        if not upcoming:  # normal between releases: BLS has not posted the next date yet
            continue
        released = {
            r["release_date"] for r in rows if r["series"] == series and r["status"] == "released"
        }
        rows = [
            r
            for r in rows
            if not (
                r["series"] == series
                and r["status"] == "scheduled"
                and r["release_date"] > today.isoformat()
            )
        ]
        for ref, d, t in upcoming:
            if d.isoformat() not in released:
                rows.append(
                    {
                        "series": series,
                        "ref_period": ref,
                        "release_date": d.isoformat(),
                        "time_et": t,
                        "status": "scheduled",
                        "source_url": cfg["schedule"],
                    }
                )
                rep.scheduled += 1
    _write(csv_path, rows)
    return rep


def http_get(url: str) -> str:
    """Real fetcher: any HTTP or network problem surfaces as OSError (requests' errors are)."""
    import requests

    r = requests.get(url, headers=UA, timeout=30)
    r.raise_for_status()
    return r.text


def events_csv_path() -> Path:
    from importlib import resources

    return Path(str(resources.files("stopwatch").joinpath("data/bls_events.csv")))
