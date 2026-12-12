"""The science: how much more trading happens after a release than on 'twin' days?

For an instant T (a release, or a twin of it) and a horizon h we count what happens in the
window [T, T+h):  number of trades, traded volume, and the absolute price move since the last
trade before T. We do the same BEFORE the instant ([T-h, T)) as a falsification check.

Then, over all releases:   R(h) = sum over releases of (activity after the release)
                                   / sum over releases of (average activity on its twin days)
R = 1 means "nothing special". A reaction is DETECTED at the first horizon where the 95%
bootstrap band (resampling releases) stays above 1 for several horizons in a row.
"""

from __future__ import annotations

import warnings
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .config import ATTRIBUTION, CHOICES, Choices
from .events import Event, Instant
from .summaries import instant_metrics, load_summary  # noqa: F401  (re-exported)

METRICS = ("trades", "volume", "move")


def ratio_curve(E: np.ndarray, P: np.ndarray, n_boot: int, seed: int) -> dict:
    """R(h) = sum(E)/sum(P) per horizon with a 95% bootstrap band over releases (rows)."""
    ok = np.isfinite(E).all(axis=1) & np.isfinite(P).all(axis=1)
    E, P = E[ok], P[ok]
    n, k = E.shape
    if n == 0:
        nan = [None] * k
        return {"n_events": 0, "R": nan, "lo": nan, "hi": nan}
    rng = np.random.default_rng(seed)
    with np.errstate(divide="ignore", invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        R = E.sum(0) / P.sum(0)
        idx = rng.integers(0, n, size=(n_boot, n))
        Rb = E[idx].sum(1) / P[idx].sum(1)
        Rb = np.where(np.isfinite(Rb), Rb, np.nan)
        lo, hi = np.nanpercentile(Rb, [2.5, 97.5], axis=0)

    def clean(a):
        return [None if not np.isfinite(x) else float(x) for x in a]

    return {"n_events": int(n), "R": clean(R), "lo": clean(lo), "hi": clean(hi)}


def permutation_pvalues(X: np.ndarray, n_perm: int, seed: int) -> dict:
    """Shuffle test. X is [releases, 3, horizons]: slot 0 = the release, slots 1-2 = its twins.
    If the release were no different from its twins, which of the three days we call 'the
    release' would not matter. Randomly re-pick it n_perm times and ask how often the shuffled
    ratio is at least as big as the real one."""
    ok = np.isfinite(X).all(axis=(1, 2))
    X = X[ok]
    n, _, k = X.shape
    if n == 0:
        return {"n_events": 0, "p": [None] * k}
    tot = X.sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        obs = X[:, 0].sum(0) / ((tot - X[:, 0]) / 2).sum(0)
        rng = np.random.default_rng(seed)
        pick = rng.integers(0, 3, size=(n_perm, n))
        chosen = X[np.arange(n)[None, :], pick]  # [n_perm, n, k]
        perm = chosen.sum(1) / ((tot[None] - chosen) / 2).sum(1)
        p = (1 + (perm >= obs[None]).sum(0)) / (n_perm + 1)
    return {
        "n_events": int(n),
        "p": [None if not np.isfinite(o) else float(x) for x, o in zip(p, obs, strict=True)],
    }


def null_false_alarm_rate(
    X: np.ndarray, horizons_ms, persistence: int, n_sims: int, n_boot: int, seed: int
) -> dict:
    """How often does the stopwatch cry wolf? Shuffle which of the three days is 'the release'
    (so there is no real news effect by construction), run the SAME detector, and count how
    often it still reports a reaction. This is the detector's false-alarm rate."""
    ok = np.isfinite(X).all(axis=(1, 2))
    X = X[ok]
    n = len(X)
    if n == 0:
        return {"n_events": 0, "rate": None}
    tot = X.sum(1)
    rng = np.random.default_rng(seed)
    hits = 0
    for k in range(n_sims):
        chosen = X[np.arange(n), rng.integers(0, 3, size=n)]
        curve = ratio_curve(chosen, (tot - chosen) / 2, n_boot, seed + k + 1)
        hits += detect(curve["lo"], horizons_ms, persistence) is not None
    return {"n_events": int(n), "rate": hits / n_sims}


def detect_p(p: list, horizons_ms, persistence: int, alpha: float = 0.05) -> int | None:
    """First horizon where p <= alpha for `persistence` horizons in a row."""
    below = np.array([x is not None and x <= alpha for x in p])
    for j in range(len(below) - persistence + 1):
        if below[j : j + persistence].all():
            return int(horizons_ms[j])
    return None


def detect(lo: list, horizons_ms, persistence: int) -> int | None:
    """First horizon where the lower band stays above 1 for `persistence` horizons in a row."""
    above = np.array([x is not None and x > 1.0 for x in lo])
    for j in range(len(above) - persistence + 1):
        if above[j : j + persistence].all():
            return int(horizons_ms[j])
    return None


def _nearest_idx(horizons_ms, target_ms: int) -> int:
    return int(np.argmin(np.abs(np.asarray(horizons_ms) - target_ms)))


def run_analysis(
    summaries_dir: Path,
    symbol: str,
    events: list[Event],
    instants: list[Instant],
    ch: Choices = CHOICES,
) -> dict:
    hz = list(ch.horizons_ms)
    by_event: dict[int, dict[str, list[Instant]]] = {}
    for i in instants:
        by_event.setdefault(i.event_index, {"event": [], "placebo": []})[i.kind].append(i)

    keys = ("trades", "volume", "move", "trades_pre", "volume_pre", "move_pre")
    rows: dict[str, list] = {f"E_{k}": [] for k in keys} | {f"P_{k}": [] for k in keys}
    kept: list[int] = []
    n_twins: list[int] = []
    perm_rows: dict[str, list] = {m: [] for m in METRICS}
    perm_series: list[str] = []
    for ei in sorted(by_event):
        grp = by_event[ei]
        if len(grp["event"]) != 1:
            continue
        ev = grp["event"][0]
        s_e = load_summary(summaries_dir, symbol, ev.id, hz)
        if s_e is None or not np.isfinite(s_e["metrics"]["trades"]).all():
            continue
        m_e = s_e["metrics"]
        twins = []
        for pl in grp["placebo"]:
            s_t = load_summary(summaries_dir, symbol, pl.id, hz)
            if s_t is not None and np.isfinite(s_t["metrics"]["trades"]).all():
                twins.append(s_t["metrics"])
        if not twins:
            continue
        kept.append(ei)
        n_twins.append(len(twins))
        if len(twins) == 2:
            perm_series.append(events[ei].series)
            for met in METRICS:
                perm_rows[met].append(np.stack([m_e[met], twins[0][met], twins[1][met]]))
        for k in keys:
            rows[f"E_{k}"].append(m_e[k])
            with warnings.catch_warnings():  # a column can be all-NaN (e.g. no earlier trade)
                warnings.simplefilter("ignore", RuntimeWarning)
                rows[f"P_{k}"].append(np.nanmean([m[k] for m in twins], axis=0))

    arr = {k: np.array(v) for k, v in rows.items()}
    series_of = np.array([events[i].series for i in kept])
    scopes = {"all": np.ones(len(kept), dtype=bool)}
    for s in sorted(set(series_of)):
        scopes[s] = series_of == s

    curves: dict = {}
    for name, mask in scopes.items():
        if not mask.any():
            continue
        post, pre = {}, {}
        for met in METRICS:
            c = ratio_curve(arr[f"E_{met}"][mask], arr[f"P_{met}"][mask], ch.n_boot, ch.seed)
            c["detect_ms"] = detect(c["lo"], hz, ch.persistence)
            post[met] = c
            cp = ratio_curve(
                arr[f"E_{met}_pre"][mask], arr[f"P_{met}_pre"][mask], ch.n_boot, ch.seed
            )
            flagged = [x is not None and x > 1.0 for x in cp["lo"]]
            cp["false_alarm_share"] = float(np.mean(flagged)) if flagged else None
            pre[met] = cp
        pm = np.array(perm_series) == name if name != "all" else np.ones(len(perm_series), bool)
        perm = {}
        for met in METRICS:
            rows_m = np.array(perm_rows[met])
            r = permutation_pvalues(
                rows_m[pm] if len(rows_m) else np.empty((0, 3, len(hz))), ch.n_perm, ch.seed
            )
            r["detect_ms"] = detect_p(r["p"], hz, ch.persistence)
            perm[met] = r
        curves[name] = {"n_events": int(mask.sum()), "post": post, "pre": pre, "perm": perm}
        if name == "all":
            curves[name]["null"] = {
                met: null_false_alarm_rate(
                    np.array(perm_rows[met]) if perm_rows[met] else np.empty((0, 3, len(hz))),
                    hz,
                    ch.persistence,
                    ch.n_null_sims,
                    ch.n_boot_null,
                    ch.seed,
                )
                for met in METRICS
            }

    j1, j60 = _nearest_idx(hz, 1_000), len(hz) - 1
    per_event = []
    for r, ei in enumerate(kept):
        e = events[ei]
        te, tp = arr["E_trades"][r, j1], arr["P_trades"][r, j1]
        per_event.append(
            {
                "series": e.series,
                "ref_period": e.ref_period,
                "date": e.release_date.isoformat(),
                "trades_event_1s": float(te),
                "trades_twin_1s": float(tp),
                "ratio_1s": float(te / tp) if tp > 0 else None,
                "move_event_1s_bps": float(arr["E_move"][r, j1]),
                "move_event_60s_bps": float(arr["E_move"][r, j60]),
            }
        )

    first = min((events[i].release_date for i in kept), default=None)
    last = max((events[i].release_date for i in kept), default=None)
    return {
        "meta": {
            "symbol": symbol.upper(),
            "attribution": ATTRIBUTION,
            "events_requested": len(events),
            "events_used": len(kept),
            "events_in_shuffle_test": len(perm_series),
            "median_twins_per_event": float(np.median(n_twins)) if n_twins else None,
            "first_release": first.isoformat() if first else None,
            "last_release": last.isoformat() if last else None,
            "choices": asdict(ch),
            "ref_horizon_1s_ms": hz[j1],
            "ref_horizon_long_ms": hz[j60],
        },
        "horizons_ms": hz,
        "curves": curves,
        "per_event": per_event,
    }
