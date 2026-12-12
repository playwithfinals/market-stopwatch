# Market Stopwatch results

**In the first 1 s after a release, BTCUSDT trading was about 6.8 times as busy as at the same time on twin days. The reaction first becomes clearly visible at 10 ms.**

Symbol `BTCUSDT`; 45 of 45 releases usable (2025-01-10 to 2026-12-04); median twin days per release: 2.0; 41 of them have both twins and are used in the shuffle test. All numbers are produced by code from `results.json`.

**Latest release in the data:** Jobs report on 2026-12-04: 512 trades in the first 1 s after it, against 55.5 on its twin days (9.2 times normal).

**Note:** the before-release check flags 80% of horizons. In the 1 s just BEFORE the release these days were already 3.7 times as busy as twin days, so part of the effect above is a busy-day effect (or traders getting ready early). Compared with that, the first 1 s after the release was about 1.9 times busier. This is a rough number, with no confidence band.

**Sanity check:** on 200 shuffled no-news tests the stopwatch still reported a reaction in 2% of them for number of trades, 2% of them for traded volume, 2% of them for price move. That is its false-alarm rate: a few percent is fine; much more and the detection time is only a rough guide.

**How to read this**
- *Normal day*: the same weekday and clock time, one week before and one week after the news.
- *Times busier*: 1x means nothing special, 2x means twice as busy.
- *Shuffle test*: a second opinion. Re-pick which of the three days is "the news day" at random; if the real one still stands out, it isn't luck.
- *False alarms before the news*: the same check for the time before the news. It should be about 0%.

| release type | releases | first clearly above normal | shuffle test | false alarms before release |
|---|---|---|---|---|
| all | 45 | 10 ms | 50 ms | 80% |
| Inflation (CPI) | 22 | 20 ms | 500 ms | 60% |
| Jobs report | 23 | 50 ms | 500 ms | 73% |

_The table counts trades. Volume and price move are in the charts and `results.json`._

![fig_one_day.png](fig_one_day.png)
*The release with the biggest reaction so far, against its twin days (not the newest one; see the line above for that).*

![fig_average_day.png](fig_average_day.png)
*The average release (red) against the average normal day (grey), second by second.*

![fig_stopwatch.png](fig_stopwatch.png)
*How many times busier than normal, as time passes after the news (red). The grey dashed line is the same check before the news; it should stay near 1x.*

_Last refresh: 2026-12-12T18:02:48+00:00 UTC. Newest release in the table: 2026-12-04. Calendar update: ok-with-warnings (CPI 2026-12-10: release page not readable yet (403 Client Error: Forbidden for url: https://www.bls.gov/news.r; CPI: schedule page unreadable (403 Client Error: Forbidden for url: https://www.bls.gov/schedule/news_release/). Days still to download: 0._

_Contains data from Binance Vision (data.binance.vision), shared under CC BY-NC-SA 4.0. Not endorsed by Binance._
