# Market Stopwatch

**How many milliseconds does Bitcoin take to react to big US economic news?**

Twice a month the US government publishes a number that moves markets (inflation, or the jobs report), always at
8:30 a.m. New York time. I wanted to see how fast Bitcoin trading reacts when that number drops, so I lined up every
Bitcoin trade around those moments and built a stopwatch for it.

![Trades per second around the biggest reaction so far, compared with its normal days](results/fig_one_day.png)

*The biggest reaction so far, against the same time on normal days. Data: Binance Vision (CC BY-NC-SA 4.0). Release times: US Bureau of Labor Statistics.*

## How it works

```
 trades
 per second
   |                  *
   |                  *    <- release day: a spike, then it settles
   |                  **
   |   ...............**......
   |   ..........................  <- normal day: steady
   +---------------------|--------------> time
                      8:30:00
                  the number is published
```

It does three things:

- Compares each news moment with the same weekday and time one week before and one week after. I call those the normal days.
- Counts how many times busier trading gets after the news, from 1 millisecond up to 60 seconds.
- Checks itself: it runs the same test on the time before the news and on shuffled days, and prints how often it gives a false alarm.

Everything comes from official sources: release times from the BLS, trades from Binance's free public archive.
[SOURCES.md](SOURCES.md) lists every fact with its link.

## What it makes

It rebuilds these into `results/` on every run:

| file | what it shows |
|---|---|
| [results.md](results/results.md) | a plain headline, the latest release, a sanity check, a small table |
| [fig_one_day.png](results/fig_one_day.png) | the release with the biggest reaction vs its normal days |
| [fig_average_day.png](results/fig_average_day.png) | the average release vs the average normal day, second by second |
| [fig_stopwatch.png](results/fig_stopwatch.png) | how many times busier than normal as time passes, plus the same check before the news |

## Run it

Clone it, then (Python 3.12 or newer):

```bash
cd market-stopwatch
pip install -e ".[dev]"
python -m stopwatch plan --sizes
python -m stopwatch refresh --max-days 1000
python -m pytest
```

- `plan --sizes` shows what it would download and how big the files are.
- `refresh` updates the release calendar, downloads only what's new (and checks the checksums), keeps a small summary
  for each moment, deletes the big files, and rebuilds the charts. On later runs it skips what's already done. Each run
  downloads up to `--max-days` daily files, oldest first.
- `pytest` runs the tests.
- For a quick small try: `python -m stopwatch refresh --start 2026-06-01 --end 2026-11-10`

## It updates itself

A GitHub Actions workflow ([refresh.yml](.github/workflows/refresh.yml)) runs every day, picks up any new data, and
rebuilds the charts and results. The first runs fill in the history, 15 days of files at a time. For your own copy,
fork it, turn on Actions, and start the Refresh workflow once. `python -m stopwatch verify-events` double-checks every
release date in the calendar against its official BLS page.

## What it can't tell you

- It shows when trading becomes visibly busier than normal. It can't say who was trading or prove what caused it.
- It measures from the scheduled 8:30:00, and it only sees executed trades, not the order book.
- A few dozen releases isn't much, so it can't see much below one second yet. It says so instead of guessing.
- It's not a trading strategy and I'm not claiming any profit.

## Papers behind this

- Andersen, Bollerslev, Diebold, Vega (2003), "Micro Effects of Macro Announcements", *American Economic Review*.
  The classic study of how prices jump after scheduled news, in currency markets. [NBER page](https://www.nber.org/papers/w8959)
- Brogaard, Hendershott, Riordan (2014), "High-Frequency Trading and Price Discovery", *Review of Financial Studies*.
  Finds that high-frequency traders' trading direction is correlated with public information such as macro news
  announcements. [DOI](https://doi.org/10.1093/rfs/hhu032)
- Ibikunle, Moews, Muravyev, Rzayev (2024), "Data-driven measures of high-frequency trading", arXiv 2405.08101.
  This is where the project started. I kept its spirit (use public data, check yourself), not its method. [arXiv](https://arxiv.org/abs/2405.08101)

## Data and license

The code is MIT ([LICENSE](LICENSE)). What it saves in `data/summaries/` and `results/` comes from Binance Vision data,
so it's CC BY-NC-SA 4.0 with credit to Binance Vision, for non-commercial use only. It's small statistics, not trade
data. Binance has not endorsed this project. My own design choices are in [config.py](src/stopwatch/config.py).
I built this with help from Claude.
