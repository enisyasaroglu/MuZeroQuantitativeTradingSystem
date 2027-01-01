# Rules for testing a signal

**Status:** written and approved on 2026-12-31, and fixed from then on. Nothing had been built, and no real signal had been tested under these rules.

## The question

Does a piece of information known today help tell which funds will do better next month? This comes **before** any strategy or AI model. If the answer is no, nothing is built on it.

## Before each test: a signal card

Agreed in writing first, then never changed:

1. **The idea:** why it should work, and who loses money if it does.
2. **The exact formula,** and whether a high value should mean higher or lower returns.
3. **The data:** its source, and the date each value was really public.

Signals made only from prices are not allowed. They have been tested here many times.

## The test

| | |
|---|---|
| **Funds** | The 34 in [muzero_v3.md](muzero_v3.md), each once it has a year of history |
| **Period** | January 2001 to December 2026, or from when the signal's data begins (at least 15 years) |
| **When** | First session of each month, using only what was public by then. Bought at the next close, held for a month |
| **Score** | Each month, rank the funds by the signal and by their next return, divided by their recent volatility. The score is the correlation between the two rankings: 0 is useless, 1 is perfect |

## It passes only if all four hold

1. **Real:** the average score is in the predicted direction, with a t-statistic of at least **3**.
2. **Steady:** it is in that direction in both halves of the period, and in at least 60% of the years.
3. **Worth trading:** holding the best third of funds beats holding all of them equally, with trading costs **doubled** (0.24% of what is traded).
4. **New:** with 12-month momentum and volatility taken out of the signal, the t-statistic is still at least 2.

**Reported, but not judged:** the score for each year, how long the signal lasts (1, 2, 3 and 6 months), how much it trades, and the cost at which the gain disappears.

## Limits on ourselves

- **One run per signal.** No changed formula, funds or dates afterwards. A repair is allowed only for a fault in the code, and is written down.
- **At most ten signals.** If none passes, the search ends, and so does MuZero for these funds.
- **Every result is published here,** and added to the project's count of trials.
- **A pass is not a strategy.** It earns the next test: does a network beat a linear model using this signal? Only live paper trading is truly unseen, as this history has been used before.

## The tool must first pass its own test

On made-up signals, before any real one:

- useless signals pass at most 1 time in 100;
- planted signals with an average score of 0.07 pass at least 75% of the time;
- changing future data never changes an earlier signal or score.

## What this test can and cannot see

Marks 1 to 3 were tried on made-up signals added to the real fund returns. The signals were grouped the way real ones are:

| True average score | Passes marks 1 to 3 |
|---:|---:|
| 0 (useless) | 0 of 1,000 |
| 0.03 | 16% |
| 0.05 | 51% |
| 0.07 | 84% |
| 0.10 | 100% |

- **Weak signals will often be missed.** A fail means "not strong enough to use here", not "worthless".
- Mark 4 has not been tried yet.
- **Funds that closed are missing** from the list.

## Amendment 1 (2026-12-31, approved before the rerun)

**A signal may trade at most 10 times the money a year more than holding all the funds equally does.** Buying and selling both count.

- **Checked first,** before any score or gain is worked out or shown. A signal over the limit is refused, and this does not use up its run or one of the ten.
- **Why:** fast signals mostly fail on trading costs, so the test could not judge them fairly (see below).
- **It was added after seeing the tool's first self-test,** which used made-up signals only.
- **The self-test then counts only signals within the limit.** Its three requirements stay the same, and it is run once, on new random numbers.

## The tool's own test, before amendment 1 (2026-12-31): missed

Built in `scripts/signal_test.py`. **No real signal has been tested, and none may be until this is settled.**

| Requirement | Result | |
|---|---|---|
| Useless signals pass at most 1 time in 100 | 2 of 2,000 | Met |
| Planted signals averaging 0.07 pass at least 75% of the time | **731 of 1,000 (73%)**, averaging 0.069 | **Missed** |
| Changing future data never changes an earlier signal or score | No change (`tests/test_signal_test.py`) | Met |

**Why it missed:** fast-changing signals. The table above used only signals built from six-month returns. This test used four speeds in equal shares:

| Planted signal built from | Extra trading a year | Passes |
|---|---:|---:|
| 21-day returns | 15 times the money | **42%** |
| 63-day returns | 8 times | 84% |
| 126-day returns | 6 times | 84% |
| 252-day returns | 4 times | 82% |

Fast signals usually fail mark 3: doubled trading costs use up the gain. That is the mark working, not a fault in the code.

**Two runs were made.** The first caught 336 of 500 (67%), but its signals averaged 0.065, weaker than the agreed 0.07. The strength was corrected, and the second run, on new random numbers, is the one above. The 75% was not changed.

## The tool's own test, after amendment 1 (2026-12-31): passed

Run once, on new random numbers. The limit refused every signal built from 21-day returns and none of the others.

| Requirement | Result | |
|---|---|---|
| Useless signals pass at most 1 time in 100 | 1 of 2,002 | Met |
| Planted signals averaging 0.07 pass at least 75% of the time | 855 of 1,002 (85%), averaging 0.069 | Met |
| Changing future data never changes an earlier signal or score | No change (`tests/test_signal_test.py`) | Met |

The tool may now be used on real signals, each with an agreed card.

## Signals tested: 2 of 10

| # | Signal | Date | Average score | t | Verdict |
|---:|---|---|---:|---:|---|
| 1 | [Country yield curves](signal_card_1.md) | 2026-12-31 | 0.003 | 0.12 | Fails marks 1, 2 and 4 |
| 2 | [Three-month fund flows](signal_card_2.md) | 2027-01-01 | 0.006 | 0.45 | Fails all four marks |
