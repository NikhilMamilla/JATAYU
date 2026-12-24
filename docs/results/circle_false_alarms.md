# Honest triangles that look like a circle: four ideas

Study of 25 December 2026, for Sathwik to decide. No rule was switched on and no agent was changed.

**The problem.** Three honest firms that pay each other all year can look like money going round. The more they trade, the more often three payments fit together by chance.

**My recommendation: don't use any of the four to drop a finding.** Each one that helps the honest firms also gives a cheat an easy way out. Idea 3 is the only one that keeps most round-sum circles, and it fails completely when the cheat uses amounts that look like bills. What we can do safely is ask: when the three payments look like bills, the officer asks for those bills. The finding stays.

## Results

300 made-up groups for each number of payments. Each cell shows 2 / 4 / 8 / 12 / 24 payments a year from each firm to the next. "Caught" means that the idea keeps at least two of the three payments we planted, not that the group was flagged by luck.

| | Honest groups flagged (lower is better) | Big circle, once | Trade-size circle, once | The same with amounts like bills | Trade-size circle, four times |
|---|---|---|---|---|---|
| **As today** | 0 / 3 / 19 / 44 / 160 | 300 / 299 / 294 / 278 / 236 | 298 / 297 / 293 / 272 / 221 | 289 / 291 / 279 / 270 / 209 | 300 / 297 / 292 / 287 / 234 |
| **1. The amount is unusual for that pair** (two of three payments are at least twice the pair's middle payment) | 0 / 0 / 0 / 0 / 8 | 224 / 237 / 232 / 229 / 201 | 18 / 14 / 21 / 21 / 24 | 32 / 14 / 33 / 25 / 26 | 0 / 0 / 16 / 16 / 20 |
| **2. The same amounts repeat** (two trips start with the same amount, within 1%) | 0 / 0 / 0 / 1 / 3 | 0 / 0 / 0 / 0 / 0 | 0 / 0 / 0 / 1 / 1 | 0 / 0 / 1 / 0 / 3 | 175 / 198 / 177 / 194 / 172 |
| **3. No bill behind it** (the first payment is a round sum in thousands) | 0 / 1 / 1 / 2 / 12 | 299 / 297 / 286 / 274 / 223 | 290 / 273 / 263 / 234 / 176 | 2 / 2 / 5 / 4 / 8 | 296 / 284 / 279 / 280 / 214 |
| **4. Paid on within a week** (each firm pays on in 7 days or less) | 0 / 0 / 3 / 4 / 17 | 75 / 82 / 65 / 68 / 56 | 75 / 70 / 65 / 49 / 50 | 73 / 67 / 58 / 73 / 38 | 135 / 148 / 133 / 133 / 80 |

## What the numbers say

- **Idea 1** misses every circle that is no bigger than the normal trade between the firms.
- **Idea 2** misses every circle that was done once. It also loses repeated circles where each firm keeps a part, because the search returns only one trip of that kind.
- **Idea 3** looks best, but only because we assumed that honest firms pay bills with GST and that nine of ten such payments aren't round. A cheat who copies the look of a bill gets away in 292 to 298 of 300 groups.
- **Idea 4** depends on how fast the cheat is. Our circles take 3 to 12 days for each step, so one slow step is enough to hide.
- **A problem we did not look for:** with 24 payments a year, today's search names the planted payments in only 209 to 236 of 300 groups. In the others, a chance match used one of them first. The officer may then be shown the wrong three payments.

## How it was made

`python -m synthetic.lab.triangles` runs it in about half a minute with the real circle search. The first script was not kept, so this is rebuilt from the description in `known_misses.md`. It finds an equal circle in 0 / 3 / 18 / 40 / 137 honest groups. The first one found 1 / 3 / 14 / 35 / 102, so the pattern is the same but mine is a little harsher.

Our choices, not facts about real firms: each pair has its own usual payment between ₹50,000 and ₹5 lakh, single payments are 40% to 160% of it, and one in ten is a round advance. Half of the planted circles are equal; in the others each firm keeps 1% to 20%. We only tested groups where all three bank statements are there. The app doesn't read single bills, so "looks like a bill" is a guess from the amount.
