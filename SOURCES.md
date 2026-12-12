# Sources: the receipts

Rule: a fact only goes into this project if it has a row here. Forums, blogs and memory are
leads, never sources. "Copy date" = when the page was read for this project (December 2026).

| # | Fact used | Official source |
|---|---|---|
| 1 | Daily SPOT aggTrades file path: `data/spot/daily/aggTrades/<SYMBOL>/<SYMBOL>-aggTrades-<YYYY-MM-DD>.zip`, plus a `.CHECKSUM` file | binance-public-data, `python/utility.py` and `python/download-aggTrade.py`: https://github.com/binance/binance-public-data |
| 2 | Column order of SPOT aggTrades; timestamps are microseconds from 2025-01-01 (milliseconds before); checksum files are sha256 | binance-public-data README: https://raw.githubusercontent.com/binance/binance-public-data/master/README.md |
| 3 | Dataset licence CC BY-NC-SA 4.0 (s.3.1); permitted non-commercial uses include academic research (s.4.1); no live proprietary trading (s.4.2); derivative work must credit Binance Vision and keep the same licence (s.4.5); no implied endorsement (s.8.2); respect rate limits (s.7.1); data derived from the datasets, including charts, is governed by the terms (s.2.4); no hosting of the datasets or derivative data feeds (s.4.3) | Dataset terms, last updated 2026-08-26: https://raw.githubusercontent.com/binance/binance-public-data/master/TERMS_AND_CONDITIONS.md |
| 4 | Spot aggregate trades merge fills from the same taker order at the same price | Binance Spot API docs, market data endpoints: https://developers.binance.com/docs/binance-spot-api-docs/rest-api/market-data-endpoints |
| 5 | Actual CPI release dates 2025-2026 (the dates in each archive file name; October 2025 not published) | BLS CPI archive: https://www.bls.gov/bls/news-release/cpi.htm (copy 2026-12-04) |
| 6 | Actual Employment Situation release dates 2025-2026 (October 2025 not published; September 2025 data on 2025-11-20) | BLS archive: https://www.bls.gov/bls/news-release/empsit.htm (copy 2026-12-04) |
| 7 | Releases are at 08:30 ET; the 2025 lapse in appropriations moved or cancelled releases | BLS calendar pages, e.g. https://www.bls.gov/schedule/news_release/empSit.htm ; revised dates: https://www.bls.gov/bls/2025-lapse-revised-release-dates.htm ; CPI embargo line "8:30 a.m. (ET)" in https://www.bls.gov/news.release/archives/cpi_05122026.htm |
| 8 | Confirmed released: Employment Situation (Nov 2026 data) on 2026-12-04 at 08:30 ET (embargo line on the official page). Scheduled, not yet confirmed: CPI (Nov 2026 data) on 2026-12-10 at 08:30 ET | https://www.bls.gov/news.release/archives/empsit_12042026.htm ; https://www.bls.gov/schedule/news_release/cpi.htm |
| 9 | Announcement surprises move exchange rates (lineage of the study design) | Andersen, Bollerslev, Diebold, Vega (2003), *American Economic Review* 93(1), 38-62; NBER w8959: https://www.nber.org/papers/w8959 |
| 10 | Brogaard, Hendershott, Riordan (2014), High-Frequency Trading and Price Discovery, Review of Financial Studies 27(8), 2267-2306: finds HFT trading direction is correlated with public information such as macro news announcements | https://doi.org/10.1093/rfs/hhu032 ; https://econpapers.repec.org/RePEc:oup:rfinst:v:27:y:2014:i:8:p:2267-2306 |
| 11 | Ibikunle, Moews, Muravyev, Rzayev, Data-driven measures of high-frequency trading (arXiv 2405.08101): the paper this project started from | https://arxiv.org/abs/2405.08101 |
| 10 | Dependency versions (resolved from PyPI by a clean install in December 2026, all tests passing): numpy 2.5.5, pandas 3.1.2, requests 2.34.2, matplotlib 3.11.2, tzdata 2026.6, pytest 9.2.0, ruff 0.17.7; Python 3.12.3 | PyPI; full list in `requirements.lock` |
| 13 | GitHub Actions facts used by the workflows: the `schedule` event can be delayed at times of high load and some queued jobs may be dropped; scheduled workflows run only on the default branch; in a public repository they are disabled after 60 days without repository activity | GitHub docs source: `content/actions/reference/workflows-and-actions/events-that-trigger-workflows.md` and `data/reusables/actions/schedule-delay.md` in https://github.com/github/docs |
| 14 | The `permissions` key in a workflow file sets what the workflow's token may do (we ask for `contents: write` so the workflow can save results) | GitHub docs source: `content/actions/tutorials/authenticate-with-github_token.md` in https://github.com/github/docs |
| 15 | Action versions pinned by commit SHA (newest tagged releases, found with `git ls-remote --tags` on the official repos): checkout v7.0.1, setup-python v7.1.0 | https://github.com/actions/checkout , https://github.com/actions/setup-python |
| 16 | Disabling and re-enabling a workflow: the workflow's options menu has **Disable workflow** and **Enable workflow** | GitHub docs source: `content/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows.md` in https://github.com/github/docs |

## Test fixtures

Copied verbatim from the official docs (see `tests/conftest.py`): the SPOT aggTrades example row
(source 2). Everything else in `tests/` is labeled TOY data that exists only to check code logic.
No research result ever comes from `tests/`.

## Not verified yet

- No real download from data.binance.vision has been run by the author tooling: the build
  environment could not reach that host. Download sizes are unknown until `plan --sizes`.
- The calendar updater (`events_update.py`) is tested on small text snippets, not on the live BLS
  pages. If a page looks different it changes nothing and prints a warning.
- Whether GitHub's machines can reach Binance Vision, and whether the workflow's own commits count as
  "repository activity" for the 60-day rule: neither is stated in the docs read. The first manual
  workflow run answers the first.
- One release was "scheduled" when this was written (2026-12-10 CPI). The daily refresh confirms it from its own
  BLS page once it is published, and then moves it to "released".
- 08:30 ET was read from release text/calendars for a sample; `verify-events` checks every row.
