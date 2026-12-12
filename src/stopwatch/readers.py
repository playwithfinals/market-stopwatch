"""Parse official daily aggTrades zips. Hard-fails on anything surprising instead of guessing.

Two facts from the official README drive this file:
  * SPOT timestamps are microseconds from 2025-01-01 onward (milliseconds before).
  * files are daily; we verify every timestamp really lies inside the UTC day of the file.
"""

from __future__ import annotations

import zipfile
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pandas as pd

from .config import AGGTRADE_COLUMNS

# ms since 1970 are ~1.6e12 and us ~1.6e15 in this decade; 1e14 splits them by ~16x each side.
_MICRO_THRESHOLD = 1e14


def to_utc(values: pd.Series) -> pd.Series:
    """Epoch integers (ms or us) -> UTC datetimes with nanosecond resolution."""
    if values.empty:
        return pd.to_datetime(values, utc=True).astype("datetime64[ns, UTC]")
    unit = "us" if values.max() >= _MICRO_THRESHOLD else "ms"
    return pd.to_datetime(values, unit=unit, utc=True).astype("datetime64[ns, UTC]")


def assert_inside_day(ts: pd.Series, day: date, what: str) -> None:
    lo = pd.Timestamp(day, tz="UTC")
    hi = lo + pd.Timedelta(days=1)
    if ts.empty:
        return
    if ts.min() < lo or ts.max() >= hi:
        raise ValueError(
            f"{what}: timestamps [{ts.min()} .. {ts.max()}] are not inside UTC day {day}. "
            "Refusing to continue; check the file and the timestamp unit."
        )


def _open_single_csv(zf: zipfile.ZipFile) -> str:
    names = [n for n in zf.namelist() if n.lower().endswith(".csv")]
    if len(names) != 1:
        raise ValueError(f"expected exactly one CSV in the zip, found {zf.namelist()}")
    return names[0]


def _has_header(zf: zipfile.ZipFile, name: str) -> bool:
    """A header row exists iff the first field is not a number (data rows start with a number)."""
    with zf.open(name) as f:
        first = f.readline().decode("utf-8").strip().split(",")[0]
    try:
        float(first)
        return False
    except ValueError:
        return True


def _to_bool(s: pd.Series) -> pd.Series:
    mapped = s.astype(str).str.lower().map({"true": True, "false": False})
    if mapped.isna().any():
        raise ValueError("boolean column holds values other than true/false")
    return mapped.astype(bool)


def iter_aggtrade_chunks(
    path: Path, day: date, chunksize: int = 1_000_000
) -> Iterator[pd.DataFrame]:
    """Stream one day of SPOT aggTrades in chunks (files can be large; never load all)."""
    with zipfile.ZipFile(path) as zf:
        name = _open_single_csv(zf)
        header = 0 if _has_header(zf, name) else None
        with zf.open(name) as f:
            reader = pd.read_csv(
                f,
                header=header,
                names=AGGTRADE_COLUMNS,
                dtype={
                    "agg_id": "int64",
                    "price": "float64",
                    "qty": "float64",
                    "first_id": "int64",
                    "last_id": "int64",
                    "ts": "int64",
                    "buyer_is_maker": "string",
                    "best_match": "string",
                },
                chunksize=chunksize,
            )
            for chunk in reader:
                chunk["ts"] = to_utc(chunk["ts"])
                assert_inside_day(chunk["ts"], day, f"aggTrades {path.name}")
                chunk["buyer_is_maker"] = _to_bool(chunk["buyer_is_maker"])
                yield chunk.drop(columns=["best_match", "first_id", "last_id"])
