# The right payments of a money circle, shown first

Measured on 31 December 2026, against `main` at `a74d714`. All data is synthetic.

**What changed.** When a circle has several trips, the officer now reads the closest one first: whole payments, then the closest amounts, then the shortest time. Before, it was the earliest one, which in busy trade is often a chance match.

**What did not change.** No money figure, no finding, no severity, no grade and no loan amount. The new rule only chooses among payments that were already in the trips of that circle.

**Where it helps.** The gain is mainly for circles of equal amounts. When each firm keeps a part of the money, there is almost no gain.

## First trip, before and after

24 payments a year from each firm to the next. Four kinds of circle are planted in every group. "First trip" means the one trip the officer reads first.

| First trip names | 300 study groups (1,200 circles) | 600 other groups (2,400 circles) |
|---|---|---|
| at least 2 of the 3 planted payments | 751 → 873 (62.6% → 72.8%) | 1,561 → 1,813 (65.0% → 75.5%) |
| all 3 | 565 → 711 (47.1% → 59.3%) | 1,182 → 1,476 (49.3% → 61.5%) |
| 2 of 3 before, but not after | 12 | 22 |

The same numbers by kind of circle:

| At least 2 of 3 | 300 study groups | 600 other groups |
|---|---|---|
| Equal amounts | 464 → 580 of 607 | 931 → 1,173 of 1,229 |
| Each firm keeps a part | 287 → 293 of 593 | 630 → 640 of 1,171 |

| All 3 | 300 study groups | 600 other groups |
|---|---|---|
| Equal amounts | 339 → 481 of 607 | 687 → 979 of 1,229 |
| Each firm keeps a part | 226 → 230 of 593 | 495 → 497 of 1,171 |

With fewer payments there is less to gain, because the first trip is usually right already. For circles where a part is kept, "all 3" is sometimes a little lower than before (for example 886 → 876 of 1,209 at 12 payments).

## The old study number

It counts a circle as named when *any* of its trips has two of the three payments, not only the first. The trips did not change, so this number did not change either: 236 / 221 / 209 / 234 of 300 at 24 payments. Honest groups flagged: 0 / 3 / 19 / 44 / 160 of 300, also as before.

## Proof that nothing else moved

The same cases ran through the real agents on `main` and on this change, and the stored results were compared.

| Cases | Number | Flagged credits, adjusted income, severity, grade, loan amount |
|---|---|---|
| Scenarios A, B, C and B with one account, 5 seeds each | 20 | identical |
| The three live demo cases, loaded as data | 3 | identical |
| Random groups with 4, 12 and 24 payments a year, honest and with a circle | 675 | identical |
| Real PDF uploads through the real worker: the three live demo cases, the 14 independent benchmark cases, and 14 lab cases (each trick twice) | 31 | identical |

In the first 698 cases every table of the store was compared. 570 of them have a circle. All 698 have a loan amount above zero. In the 31 upload cases the findings, metrics, messages, objections, policy results, grades and loan proposals were compared, without ids and times, which are new for every upload. They show no difference at all; 4 of them have a circle, each with one trip to choose from.

What does differ, and only in cases where another trip is shown first:

- the days and the spread of the shown trip, and the order of its evidence;
- when a circle has more than 60 rows of evidence, which other rows of the same circle fill the last places of the list. The policy result, the objections and the memo repeat that list, so the ids made from it differ as well. Their number, their codes and their severity are the same.

**Same input, same result.** A tie is decided by date and evidence id, and the limit counts steps, not seconds. The tests run each case twice, and again with the statements and the rows in another order.

**Very busy trade.** With 300 payments for each pair, the search took 7.6 seconds before and 7.2 seconds after, so the difference is noise.

## How to run it

`python -m synthetic.lab.triangles 300 0` gives the study groups and `python -m synthetic.lab.triangles 600 300` the other ones. The comparison of full cases was made with a script that is not in the repo.

The circles are made by us: 3 to 12 days for each step, half with equal amounts, the others with 1% to 20% kept. Real circles can look different.
