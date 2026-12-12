from datetime import date, time

import pandas as pd

from stopwatch.events import Event, build_instants, instant_utc, load_events, parse_embargo


def test_event_counts_and_scheduled_flag():
    assert len(load_events()) == 45
    assert len(load_events(include_scheduled=True)) == 46
    sched = [e for e in load_events(include_scheduled=True) if e.status == "scheduled"]
    assert {e.release_date for e in sched} == {date(2026, 12, 10)}


def test_every_source_url_embeds_its_own_release_date():
    for e in load_events():
        mmddyyyy = e.source_url.rsplit("_", 1)[1].split(".")[0]
        assert mmddyyyy == e.release_date.strftime("%m%d%Y"), e


def test_release_days_are_weekdays_at_0830():
    for e in load_events():
        assert e.release_date.weekday() < 5
        assert e.time_et == time(8, 30)


def test_shutdown_gap_is_respected():
    refs = {(e.series, e.ref_period) for e in load_events()}
    assert ("CPI", "Oct 2025") not in refs
    assert ("EmploymentSituation", "Oct 2025") not in refs
    sep_jobs = [
        e for e in load_events() if (e.series, e.ref_period) == ("EmploymentSituation", "Sep 2025")
    ]
    assert sep_jobs[0].release_date == date(2025, 11, 20)


def test_eastern_to_utc_handles_daylight_saving():
    assert instant_utc(date(2026, 3, 6), time(8, 30)) == pd.Timestamp(
        "2026-03-06 13:30", tz="UTC"
    )  # EST
    assert instant_utc(date(2026, 5, 12), time(8, 30)) == pd.Timestamp(
        "2026-05-12 12:30", tz="UTC"
    )  # EDT
    # US daylight saving began on 9 March 2025: the two sides differ by one hour.
    assert instant_utc(date(2025, 3, 7), time(8, 30)).hour == 13
    assert instant_utc(date(2025, 3, 12), time(8, 30)).hour == 12


def test_twins_skip_release_days_and_future_days():
    evs = [
        Event("CPI", "x", date(2026, 3, 11), time(8, 30), "released", "u"),
        Event("EmploymentSituation", "y", date(2026, 3, 18), time(8, 30), "released", "u"),
    ]
    ins = build_instants(evs, (-1, 1), as_of=date(2026, 3, 20))
    ids = {i.id for i in ins}
    assert "CPI-2026-03-11-twin+1" not in ids  # +1 week is the other release day
    assert "EmploymentSituation-2026-03-18-twin-1" not in ids  # -1 week is the other release day
    assert "CPI-2026-03-11-twin-1" in ids
    assert "EmploymentSituation-2026-03-18-twin+1" not in ids  # 25 March is after as_of
    assert sum(i.kind == "event" for i in ins) == 2


def test_parse_embargo_line_from_official_release_text():
    text = (
        "Transmission of material in this release is embargoed until                \n"
        "8:30 a.m. (ET) Tuesday, May 12, 2026           USDL-26-0721"
    )
    assert parse_embargo(text) == (date(2026, 5, 12), time(8, 30))
    assert parse_embargo("nothing here") is None
