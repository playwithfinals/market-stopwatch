from datetime import date

from stopwatch.events import load_events
from stopwatch.events_update import SERIES, parse_schedule, update_events

SCHED = (
    "<table><tr><td>November 2026</td><td>Dec. 10, 2026</td><td>08:30 AM</td></tr>"
    "<tr><td>December 2026</td><td>Jan. 13, 2027</td><td>08:30 AM</td></tr></table>"
)
PAST_ONLY = "<td>October 2026</td><td>Nov. 06, 2026</td><td>08:30 AM</td>"
EMBARGO = "embargoed until 8:30 a.m. (ET) {wd}, {md}"
CPI_PAGE = "https://www.bls.gov/news.release/archives/cpi_12042026.htm"
CPI_SCHED = SERIES["CPI"]["schedule"]
JOBS_SCHED = SERIES["EmploymentSituation"]["schedule"]


def fake(pages):
    def get(url):
        if url not in pages:
            raise OSError("HTTP 404")
        return pages[url]

    return get


def _csv(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text(
        "series,ref_period,release_date,time_et,status,source_url\n"
        "CPI,Dec 2024,2025-01-15,08:30,released,u1\n"
        "CPI,Nov 2026,2026-12-04,08:30,scheduled,sched\n",
        encoding="utf-8",
    )
    return p


def test_parse_schedule_rows():
    assert parse_schedule(SCHED) == [
        ("November 2026", date(2026, 12, 10), "08:30"),
        ("December 2026", date(2027, 1, 13), "08:30"),
    ]


def test_due_release_is_confirmed_and_upcoming_dates_are_refreshed(tmp_path):
    p = _csv(tmp_path)
    pages = {
        CPI_PAGE: EMBARGO.format(wd="Friday", md="December 4, 2026"),
        CPI_SCHED: SCHED,
        JOBS_SCHED: "",
    }
    rep = update_events(p, fake(pages), today=date(2026, 12, 5))
    text = p.read_text()
    assert rep.promoted == ["CPI 2026-12-04"] and rep.scheduled == 2
    assert f"CPI,Nov 2026,2026-12-04,08:30,released,{CPI_PAGE}" in text
    assert "scheduled" in text and "2026-12-10" in text and "2027-01-13" in text
    assert any(
        "Employment" in w for w in rep.warnings
    )  # an unreadable page is reported, not hidden


def test_pages_that_fail_change_nothing_and_say_so(tmp_path):
    p = _csv(tmp_path)
    before = p.read_text()
    rep = update_events(p, fake({}), today=date(2026, 12, 5))
    assert p.read_text() == before and not rep.promoted and len(rep.warnings) >= 3


def test_page_with_a_different_date_is_not_trusted(tmp_path):
    p = _csv(tmp_path)
    pages = {
        CPI_PAGE: EMBARGO.format(wd="Saturday", md="December 5, 2026"),
        CPI_SCHED: PAST_ONLY,
        JOBS_SCHED: PAST_ONLY,
    }
    rep = update_events(p, fake(pages), today=date(2026, 12, 5))
    assert not rep.promoted and any("does not confirm" in w for w in rep.warnings)
    assert "CPI,Nov 2026,2026-12-04,08:30,scheduled" in p.read_text()


def test_release_page_not_posted_yet_is_retried_next_time(tmp_path):
    p = _csv(tmp_path)
    rep = update_events(p, fake({CPI_SCHED: SCHED, JOBS_SCHED: SCHED}), today=date(2026, 12, 5))
    assert not rep.promoted and any("will retry" in w for w in rep.warnings)
    assert "CPI,Nov 2026,2026-12-04,08:30,scheduled" in p.read_text()


def test_no_warning_when_bls_has_not_posted_the_next_date_yet(tmp_path):
    p = _csv(tmp_path)
    pages = {
        CPI_PAGE: EMBARGO.format(wd="Friday", md="December 4, 2026"),
        CPI_SCHED: PAST_ONLY,
        JOBS_SCHED: PAST_ONLY,
    }
    rep = update_events(p, fake(pages), today=date(2026, 12, 5))
    assert not any("schedule page" in w for w in rep.warnings)


def test_shipped_calendar_still_loads():
    assert len(load_events()) == 45
