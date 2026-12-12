"""Cut small windows of trades around each moment out of the big daily files.

Each daily zip is streamed once; only +-pad seconds around the moments of that day are looked at,
and each becomes a ~2 KB summary (see summaries.py). The big zip is then deleted: the manifest
(data/raw/manifest.jsonl) keeps its sha256.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from pathlib import Path

import pandas as pd

from .config import BASE_URL, CHOICES, daily_path
from .events import Instant
from .fetch import ChecksumError, fetch_one
from .readers import iter_aggtrade_chunks
from .summaries import save_summary, summarize_instant, summary_path


def slice_day(
    zip_path: Path, day: date, instants: list[Instant], pad_s: int
) -> dict[str, pd.DataFrame]:
    pad = pd.Timedelta(seconds=pad_s)
    spans = {i.id: (i.ts - pad, i.ts + pad) for i in instants}
    parts: dict[str, list[pd.DataFrame]] = defaultdict(list)
    for chunk in iter_aggtrade_chunks(zip_path, day):
        for iid, (lo, hi) in spans.items():
            m = (chunk["ts"] >= lo) & (chunk["ts"] < hi)
            if m.any():
                parts[iid].append(chunk.loc[m])
    return {
        iid: pd.concat(parts[iid], ignore_index=True)
        if iid in parts
        else pd.DataFrame(columns=["agg_id", "price", "qty", "ts", "buyer_is_maker"])
        for iid in spans
    }


def plan_days(instants: list[Instant]) -> list[date]:
    return sorted({i.utc_day for i in instants})


def _tombstone(summaries_dir: Path, symbol: str, instant_id: str) -> Path:
    return summary_path(summaries_dir, symbol, instant_id).with_suffix(".empty")


def _mark_empty(summaries_dir: Path, symbol: str, instant_id: str) -> None:
    p = _tombstone(summaries_dir, symbol, instant_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch()


def _done(summaries_dir: Path, symbol: str, instant_id: str) -> bool:
    return (
        summary_path(summaries_dir, symbol, instant_id).exists()
        or _tombstone(summaries_dir, symbol, instant_id).exists()
    )


def collect(
    symbol: str,
    instants: list[Instant],
    raw_dir: Path,
    summaries_dir: Path,
    *,
    base_url: str = BASE_URL,
    pad_s: int = CHOICES.slice_pad_s,
    horizons_ms: tuple[int, ...] = CHOICES.horizons_ms,
    pause_s: float = CHOICES.request_pause_s,
    max_days: int | None = None,
) -> dict[str, int]:
    """For every UTC day that still lacks summaries: fetch (checksum-verified) -> cut windows ->
    save a tiny summary per moment -> delete the big zip. Safe to re-run: finished moments are
    skipped. `max_days` caps the downloads of one run; the next run continues where this stopped."""
    import time

    import requests

    by_day: dict[date, list[Instant]] = defaultdict(list)
    for i in instants:
        by_day[i.utc_day].append(i)
    stats = {
        "days_done": 0,
        "days_skipped": 0,
        "days_missing": 0,
        "days_failed": 0,
        "summaries": 0,
        "empty_windows": 0,
        "days_left": 0,
    }
    with requests.Session() as session:
        for day in sorted(by_day):
            todo = [i for i in by_day[day] if not _done(summaries_dir, symbol, i.id)]
            if not todo:
                stats["days_skipped"] += 1
                continue
            if max_days is not None and stats["days_done"] >= max_days:
                stats["days_left"] += 1
                continue
            rel = daily_path(symbol, day)
            try:
                res = fetch_one(rel, raw_dir, base_url=base_url, session=session)
            except (RuntimeError, requests.RequestException, ChecksumError) as exc:
                stats["days_failed"] += 1  # reported loudly; the run carries on with other days
                print(f"[FAILED    ] {rel}: {exc}")
                continue
            print(f"[{res.status:10}] {rel}")
            if res.status == "missing":
                stats["days_missing"] += 1
                continue
            zip_path = raw_dir / rel
            by_id = {i.id: i for i in todo}
            for iid, df in slice_day(zip_path, day, todo, pad_s).items():
                summ = summarize_instant(df, by_id[iid].ts, horizons_ms)
                if summ is not None:
                    save_summary(summaries_dir, symbol, iid, summ)
                    stats["summaries"] += 1
                else:  # archive files never change, so do not re-download this day again
                    _mark_empty(summaries_dir, symbol, iid)
                    stats["empty_windows"] += 1
            zip_path.unlink(missing_ok=True)
            zip_path.with_name(zip_path.name + ".CHECKSUM").unlink(missing_ok=True)
            stats["days_done"] += 1
            if res.status == "downloaded":
                time.sleep(pause_s)
    return stats
