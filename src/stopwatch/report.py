"""Figures and a short results.md. Every number is read from results.json, never typed."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter, NullFormatter

LABELS = {"trades": "number of trades", "volume": "traded volume (BTC)", "move": "price move (bps)"}
SERIES_NAMES = {"CPI": "Inflation (CPI)", "EmploymentSituation": "Jobs report"}


def fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "not detected"
    return f"{ms:g} ms" if ms < 1000 else f"{ms / 1000:g} s"


def _arr(xs):
    a = np.array([np.nan if x is None else x for x in xs], dtype=float)
    return np.where(a > 0, a, np.nan)  # a log axis cannot show zero: leave a gap instead


def _axis_ticks(ax, hz):
    ticks = [t for t in (1, 10, 100, 1_000, 10_000, 60_000) if hz[0] <= t <= hz[-1]]
    ax.set_xscale("log")
    ax.set_xticks(ticks)
    ax.set_xticklabels([fmt_ms(t) for t in ticks])
    ax.minorticks_off()


def plot_stopwatch(res: dict, out: Path) -> Path:
    """One chart: how many times busier than a normal day, after the news (red) and, as an
    sanity check, before the news (grey; it should stay near 1x)."""
    hz = np.array(res["horizons_ms"])
    c = res["curves"]["all"]
    post, pre = c["post"]["trades"], c["pre"]["trades"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.fill_between(hz, _arr(post["lo"]), _arr(post["hi"]), color="crimson", alpha=0.15)
    ax.plot(hz, _arr(post["R"]), color="crimson", marker="o", ms=4, lw=2, label="after the news")
    ax.plot(
        hz,
        _arr(pre["R"]),
        color="gray",
        ls="--",
        marker="o",
        ms=3,
        lw=1.5,
        label="before the news (should stay near 1x)",
    )
    ax.axhline(1.0, color="black", lw=0.8)
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}x"))
    ax.yaxis.set_minor_formatter(NullFormatter())
    _axis_ticks(ax, hz)
    d = post.get("detect_ms")
    if d is not None:
        ax.axvline(d, color="crimson", lw=1, ls=":")
        ax.text(
            d,
            ax.get_ylim()[1],
            f" clearly above normal\n from {fmt_ms(d)}",
            color="crimson",
            va="top",
            fontsize=9,
        )
    ax.set_xlabel("time since the news (red) or before it (grey)")
    ax.set_ylabel("times busier than a normal day")
    ax.set_title(
        f"How much busier than normal?  ({res['meta']['symbol']}, {post['n_events']} releases)",
        fontsize=11,
    )
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    fig.savefig(out.with_suffix(".pdf"), metadata={"CreationDate": None})  # same bytes every run
    plt.close(fig)
    return out


def plot_one_day(
    res: dict, summaries_dir: Path, symbol: str, instants: list, out: Path
) -> Path | None:
    """The easiest chart: trades per second around ONE real release vs its twin days."""
    from .summaries import load_summary

    pe = [e for e in res["per_event"] if e["ratio_1s"] is not None]
    if not pe:
        return None
    best = max(pe, key=lambda e: e["ratio_1s"])
    tag = f"{best['series']}-{best['date']}-"
    edges = np.arange(-60, 60)
    fig, ax = plt.subplots(figsize=(8, 4))
    drew = False
    for inst in [i for i in instants if i.id.startswith(tag)]:
        s = load_summary(summaries_dir, symbol, inst.id, res["horizons_ms"])
        if s is None:
            continue
        drew = True
        if inst.kind == "event":
            ax.step(
                edges,
                s["per_second"],
                where="post",
                lw=2,
                color="crimson",
                label="release day",
                zorder=3,
            )
        else:
            ax.step(
                edges,
                s["per_second"],
                where="post",
                lw=1,
                color="gray",
                alpha=0.7,
                label="twin day (same weekday & time)",
            )
    if not drew:
        plt.close(fig)
        return None
    ax.axvline(0, color="black", lw=1, ls="--")
    ax.text(0, ax.get_ylim()[1], " release (8:30:00 New York)", va="top", fontsize=8)
    handles, labels = ax.get_legend_handles_labels()
    uniq = dict(zip(labels, handles, strict=False))
    ax.legend(uniq.values(), uniq.keys(), fontsize=8)
    ax.set_xlabel("seconds from the release")
    ax.set_ylabel("trades per second")
    name = SERIES_NAMES.get(best["series"], best["series"])
    ax.set_title(
        f"The biggest reaction so far: {name} on {best['date']}  ({symbol.upper()})", fontsize=10
    )
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    fig.savefig(out.with_suffix(".pdf"), metadata={"CreationDate": None})  # same bytes every run
    plt.close(fig)
    return out


def plot_average_day(
    res: dict, summaries_dir: Path, symbol: str, instants: list, out: Path
) -> Path | None:
    """Average trades per second, second by second: release days (red) vs normal days (grey)."""
    from .summaries import load_summary

    groups: dict = {}
    for i in instants:
        g = groups.setdefault(i.event_index, {"event": None, "twins": []})
        s = load_summary(summaries_dir, symbol, i.id, res["horizons_ms"])
        if s is None:
            continue
        if i.kind == "event":
            g["event"] = np.array(s["per_second"], dtype=float)
        else:
            g["twins"].append(np.array(s["per_second"], dtype=float))
    both = [g for g in groups.values() if g["event"] is not None and g["twins"]]
    if not both:
        return None
    release = np.mean([g["event"] for g in both], axis=0)
    normal = np.mean([np.mean(g["twins"], axis=0) for g in both], axis=0)
    x = np.arange(-60, 60)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.fill_between(x, normal, step="post", color="gray", alpha=0.25)
    ax.step(x, normal, where="post", color="gray", lw=1.5, label="average normal day")
    ax.step(x, release, where="post", color="crimson", lw=2, label="average release day")
    ax.axvline(0, color="black", lw=1, ls="--")
    ax.text(0, ax.get_ylim()[1], " the news lands (8:30:00 New York)", va="top", fontsize=8)
    ax.set_xlabel("seconds from the news")
    ax.set_ylabel("trades per second")
    ax.set_title(
        f"The average release vs the average normal day  ({len(both)} releases)", fontsize=11
    )
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(out, dpi=160)
    fig.savefig(out.with_suffix(".pdf"), metadata={"CreationDate": None})  # same bytes every run
    plt.close(fig)
    return out


HOW_TO_READ = (
    "**How to read this**\n"
    "- *Normal day*: the same weekday and clock time, one week before and one week after the news.\n"
    "- *Times busier*: 1x means nothing special, 2x means twice as busy.\n"
    '- *Shuffle test*: a second opinion. Re-pick which of the three days is "the news day" at random; '
    "if the real one still stands out, it isn't luck.\n"
    "- *False alarms before the news*: the same check for the time before the news. It should be about 0%."
)


def sanity_line(res: dict) -> str:
    """How often the stopwatch cries wolf when there is no news (shuffled days)."""
    null = res["curves"]["all"].get("null")
    if not null:
        return ""
    parts = [
        f"{null[m]['rate']:.0%} of them for {LABELS[m].split(' (')[0]}"
        for m in ("trades", "volume", "move")
        if null[m]["rate"] is not None
    ]
    if not parts:
        return ""
    n = res["meta"]["choices"]["n_null_sims"]
    return (
        f"**Sanity check:** on {n} shuffled no-news tests the stopwatch still reported a reaction "
        f"in {', '.join(parts)}. That is its false-alarm rate: a few percent is fine; "
        "much more and the detection time is only a rough guide."
    )


def latest_line(res: dict) -> str:
    """Proof the project is current: how the NEWEST release in the data behaved."""
    rows = [e for e in res["per_event"] if e["ratio_1s"] is not None]
    if not rows:
        return ""
    e = max(rows, key=lambda r: r["date"])
    when = fmt_ms(res["meta"]["ref_horizon_1s_ms"])
    name = SERIES_NAMES.get(e["series"], e["series"])
    return (
        f"**Latest release in the data:** {name} on {e['date']}: {e['trades_event_1s']:.0f} trades in the "
        f"first {when} after it, against {e['trades_twin_1s']:.1f} on its twin days "
        f"({e['ratio_1s']:.1f} times normal)."
    )


def baseline_line(res: dict) -> str:
    """If release days were already busier BEFORE the news, say so and give the net jump."""
    c = res["curves"]["all"]
    fa = c["pre"]["trades"]["false_alarm_share"]
    hz = res["horizons_ms"]
    j = int(np.argmin(np.abs(np.array(hz) - 1000)))
    r_post, r_pre = c["post"]["trades"]["R"][j], c["pre"]["trades"]["R"][j]
    if fa is None or fa <= 0.10 or r_post is None or r_pre is None or r_pre <= 1:
        return ""
    when = fmt_ms(hz[j])
    return (
        f"**Note:** the before-release check flags {fa:.0%} of horizons. In the {when} just BEFORE "
        f"the release these days were already {r_pre:.1f} times as busy as twin days, so part of the "
        f"effect above is a busy-day effect (or traders getting ready early). Compared with that, the "
        f"first {when} after the release was about {r_post / r_pre:.1f} times busier. This is a "
        "rough number, with no confidence band."
    )


def headline(res: dict) -> str:
    """One plain-English sentence from the numbers (no typing by hand)."""
    allc = res["curves"]["all"]["post"]["trades"]
    hz = res["horizons_ms"]
    j = int(np.argmin(np.abs(np.array(hz) - 1000)))
    r = allc["R"][j]
    sym = res["meta"]["symbol"]
    parts = []
    if r is not None:
        parts.append(
            f"In the first {fmt_ms(hz[j])} after a release, {sym} trading was about {r:.1f} times "
            "as busy as at the same time on twin days."
        )
    d = allc["detect_ms"]
    parts.append(
        f"The reaction first becomes clearly visible at {fmt_ms(d)}."
        if d is not None
        else "No reaction is clearly visible at the horizons we tested."
    )
    return " ".join(parts)


def write_report(
    res: dict,
    out_dir: Path,
    summaries_dir: Path | None = None,
    symbol: str | None = None,
    instants: list | None = None,
    note: str = "",
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(res, indent=2))
    figs = []
    if summaries_dir is not None and instants is not None:
        sym = symbol or res["meta"]["symbol"]
        if plot_one_day(res, summaries_dir, sym, instants, out_dir / "fig_one_day.png"):
            figs.append("fig_one_day.png")
        if plot_average_day(res, summaries_dir, sym, instants, out_dir / "fig_average_day.png"):
            figs.append("fig_average_day.png")
    plot_stopwatch(res, out_dir / "fig_stopwatch.png")
    figs.append("fig_stopwatch.png")

    m = res["meta"]
    lines = [
        "# Market Stopwatch results",
        "",
        f"**{headline(res)}**",
        "",
        (
            f"Symbol `{m['symbol']}`; {m['events_used']} of {m['events_requested']} releases usable "
            f"({m['first_release']} to {m['last_release']}); median twin days per release: "
            f"{m['median_twins_per_event']}; {m['events_in_shuffle_test']} of them have both twins and "
            "are used in the shuffle test. All numbers are produced by code from `results.json`."
        ),
        "",
        latest_line(res),
        "",
        baseline_line(res),
        "",
        sanity_line(res),
        "",
        HOW_TO_READ,
        "",
        "| release type | releases | first clearly above normal | shuffle test | false alarms before release |",
        "|---|---|---|---|---|",
    ]
    for scope, c in res["curves"].items():
        fa = c["pre"]["trades"]["false_alarm_share"]
        lines.append(
            f"| {SERIES_NAMES.get(scope, scope)} | {c['n_events']} | "
            f"{fmt_ms(c['post']['trades']['detect_ms'])} | "
            f"{fmt_ms(c['perm']['trades']['detect_ms'])} | "
            f"{'n/a' if fa is None else f'{fa:.0%}'} |"
        )
    lines += [
        "",
        "_The table counts trades. Volume and price move are in the charts and `results.json`._",
    ]
    captions = {
        "fig_one_day.png": "The release with the biggest reaction so far, against its twin days (not the newest one; see the line above for that).",
        "fig_average_day.png": "The average release (red) against the average normal day (grey), second by second.",
        "fig_stopwatch.png": "How many times busier than normal, as time passes after the news (red). The grey dashed line is the same check before the news; it should stay near 1x.",
    }
    for f in figs:
        lines += ["", f"![{f}]({f})", f"*{captions[f]}*"]
    if note:
        lines += ["", note]
    lines += ["", f"_{res['meta']['attribution']}_"]
    path = out_dir / "results.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
