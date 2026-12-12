"""Constants and official URL/path patterns.

Every value either comes from an official source (named in the comment) or is tagged
`CHOICE` (our own design decision, listed in the README 'Choices register').
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

# Source: binance/binance-public-data -> python/enums.py (BASE_URL)
BASE_URL = "https://data.binance.vision/"

# Source: binance-public-data README, SPOT "AggTrades" table (column order).
AGGTRADE_COLUMNS = [
    "agg_id",
    "price",
    "qty",
    "first_id",
    "last_id",
    "ts",
    "buyer_is_maker",
    "best_match",
]


# Source: Binance Vision dataset terms s.4.5: redistributed derivative work must credit Binance Vision
# and stay under CC BY-NC-SA 4.0. Written into every summary, into results.json/results.md, and onto
# every chart.
ATTRIBUTION = (
    "Contains data from Binance Vision (data.binance.vision), shared under CC BY-NC-SA 4.0. "
    "Not endorsed by Binance."
)


def daily_path(symbol: str, day: date) -> str:
    """Relative path of a SPOT daily aggTrades file on data.binance.vision.

    Source: python/utility.py `get_path` + python/download-aggTrade.py (official scripts).
    """
    sym = symbol.upper()
    return f"data/spot/daily/aggTrades/{sym}/{sym}-aggTrades-{day.isoformat()}.zip"


@dataclass(frozen=True)
class Choices:
    """Our own design decisions. Every field is listed in README -> 'Choices register'."""

    # CHOICE: time horizons after (and before) the release, in milliseconds. Log-spaced so the
    # first millisecond and the first minute both get a look.
    horizons_ms: tuple[int, ...] = (
        1,
        2,
        5,
        10,
        20,
        50,
        100,
        200,
        500,
        1_000,
        2_000,
        5_000,
        10_000,
        30_000,
        60_000,
    )
    # CHOICE: keep +-120 s of trades around every instant (the analysis uses at most 60 s).
    slice_pad_s: int = 120
    # CHOICE: "twin" days = same weekday, this many weeks away (-1 = one week before).
    placebo_weeks: tuple[int, ...] = (-1, 1)
    # CHOICE: a reaction counts as detected only if the confidence band stays above 1 for this
    # many consecutive horizons (avoids one-off flukes).
    persistence: int = 3
    # CHOICE: bootstrap repetitions, permutation-test shuffles, and seed.
    n_boot: int = 2000
    n_perm: int = 2000
    # CHOICE: how often to test the detector on shuffled (no-news) data, and bootstrap size inside.
    n_null_sims: int = 200
    n_boot_null: int = 200
    seed: int = 0
    # CHOICE: polite pause between downloads (Dataset Terms s.7 ask us to respect rate limits;
    # no numeric limit was found in the official files we read, so we stay conservative).
    request_pause_s: float = 0.5


CHOICES = Choices()
