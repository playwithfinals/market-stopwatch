"""Shared helpers. Anything built here is TOY data used only to test code logic.
Real research data never comes from this folder; official-doc payloads are copied verbatim."""

import zipfile
from pathlib import Path

# Verbatim from the official binance-public-data README (SPOT AggTrades example row).
OFFICIAL_AGGTRADE_ROW = "0,0.20000000,50.00000000,0,0,1735689600010866,False,True"


def make_zip(path: Path, csv_text: str, name: str = "x.csv") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(name, csv_text)
    return path


def agg_rows(rows):
    """rows: (agg_id, price, qty, ts_value, buyer_is_maker) -> CSV text in the official layout."""
    return (
        "\n".join(
            f"{a},{p},{q},{a},{a},{t},{'True' if m else 'False'},True" for a, p, q, t, m in rows
        )
        + "\n"
    )
