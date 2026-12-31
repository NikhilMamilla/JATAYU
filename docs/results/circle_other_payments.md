# When other payments also fit a money circle

Measured on 31 December 2026, on `main` at `79293206` plus this change. All data is synthetic: the first 150 groups for each number of payments of the circle study (`synthetic/lab/triangles.py`).

A circle is found when payments between the same firms go round and come back. In busy trade, more than one set of payments can do that. The finding now says so, and the officer is told to ask for the bills.

| Payments a year from each firm to the next | 2 | 4 | 8 | 12 | 24 |
|---|---|---|---|---|---|
| Circle planted once: another set also fits | 26 of 444 | 32 of 449 | 72 of 449 | 103 of 447 | 264 of 447 |
| Circle planted four times a year | 145 of 150 | 144 of 150 | 140 of 150 | 143 of 150 | 134 of 150 |
| Honest firms that are flagged by chance | none flagged | 0 of 2 | 0 of 9 | 3 of 20 | 43 of 77 |

- The more the firms trade, the less sure it is which payments belong to the circle.
- A circle that went round several times almost always says it, because each of its trips is a set that fits.
- **It is not a sign of honest trade.** It says that the evidence is not unique, not that the circle is false. No finding is dropped or made weaker.
- The circle of the demo case has one fitting set, so nothing is said there.

**The limit.** The count stopped early in none of these groups. It does stop with 300 payments of different amounts for each pair, or with 120 equal ones. Then no number is given. In both of these cases another set was already known, so the officer is still told.

**The cost.** At most 1.8 seconds more in the heaviest case tried (5 firms, 60 equal payments for each pair).

**The circle study did not change.** Honest groups flagged: 0 / 3 / 19 / 44 / 160 of 300. Circles named at 24 payments: 236 / 221 / 209 / 234 of 300. The first-trip numbers are those in `circle_first_trip.md`.
