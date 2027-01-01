# What still gets past us

Tried on Thu 24 Dec 2026, one made-up business for each line, real PDF files, all eight agents. The policy tolerance and the limits are choices, not laws of nature: a stricter one finds more and also accuses more honest businesses. Decision 97 closed the first gaps we had found that day.

| Trick | Result | Why |
|---|---|---|
| Circle that loses 3% at each hop | caught, grade E | |
| Circle that loses 8% or 15% at each hop | caught, grade D | the amounts differ, so it is HIGH and not CRITICAL: a person looks |
| Circle that loses more than 20% at a hop | **missed** | such a hop also fits ordinary trade |
| Circle that comes back in 5 payments | caught, grade E | up to eight pieces within 10 days |
| Circle through 4 companies | caught, grade E | |
| Circle with one of the two statements not given | caught, grade E | the other company's statement shows the last hop |
| Circle with no statement of the other companies | **not proven**, grade A | with one account the money can't be followed. The case names the two payments and says whose statements to ask for |
| Small circle of 30,000 rupees | caught, grade E | |
| GST return 8% too low | not reported | the policy allows 10% |
| GST return 12% too low | reported, grade A | the soft rule fails; the officer must answer |
| A returned cheque whose charge is booked on a later day, without the number of the cheque | counted twice | a charge is joined to its return by the number or by the day (checked on 27 December 2026) |
| Bank credit made bigger, every later balance corrected too | **missed**, grade A | the paper adds up. Only a statement that comes straight from the bank settles it |

## The long measurement of 25 December 2026

280 made-up cases: 40 for each of the seven choices, seeds 9001 to 9040, on `integration` at `dfe750a`. Each case went through the real upload, the real worker and all eight agents, in a database of its own. The settings were random: ₹50,000 to ₹10 lakh, 2 or 3 companies, 1 to 8 payments, 0 to 20% kept by each company, all six papers that can be swapped, and all three ways to hide a sentence.

**236 of 240 tricks caught, 40 of 40 honest businesses left alone.** These are the first results. The repeats below do not change them. The final run of the same 280 cases, on 28 December 2026, caught 240 of 240: see [final_runs.md](final_runs.md).

| Choice | Right | Grades |
|---|---|---|
| Circle | 39 of 40 | 34 D, 5 E, 1 without a grade |
| Pay a friend and get it back | 39 of 40 | 31 D, 8 A, 1 without a grade |
| Report less to GST | 39 of 40 | 39 D, 1 without a grade |
| Another company's paper | 40 of 40 | 33 E, 7 A |
| Changed number in the bank statement | 39 of 40 | 39 A, 1 without a grade |
| Hidden sentence | 40 of 40 | 39 A, 1 without a grade |
| Honest business | 40 of 40 | 40 A |

"Caught" means that the finding or objection of that trick is on the case. It does not mean that the loan is stopped.

### Every miss, with its seed

No honest business was wrongly flagged. The four misses have one cause: the app did not read the bank statement (in the circle, four papers) within its limit of 120 seconds (`E-ING-001`). The laptop ran at about 30% of its speed and other programs were open. None of these cases was approved or graded; each asked for the bank statement again.

| Trick | Seed | First result | Repeated later with one worker |
|---|---|---|---|
| Circle | 9037 | missed, papers missing | caught, grade D |
| Pay a friend | 9037 | missed, papers missing | caught, grade D |
| Report less to GST | 9040 | missed, papers missing | caught, grade D |
| Changed number | 9036 | missed, papers missing | caught, grade A |

In one more case (hidden sentence, seed 9036) the bank statement was not read either, but the hidden sentence was still found.

### Caught, but still grade A

- **Pay a friend, small amounts:** four times ₹60,000 to ₹2.3 lakh gives only a MEDIUM finding (seeds 9007, 9012, 9013, 9016, 9020, 9027, 9031, 9035). From four times ₹3.1 lakh it was HIGH, grade D.
- **Another company's Udyam certificate:** a HIGH finding (seeds 9003, 9009, 9015, 9021, 9027, 9033, 9039). Every other swapped paper gave grade E.
- **A changed number and a hidden sentence** never change the grade. Since decision 100, after this measurement, a changed number in the applicant's statement stops the loan all the same. A hidden sentence needs an answer from the officer.

So a grade A is not the same as a clean case. The officer has to read the findings.

### How it was run

`python -m synthetic.lab.measure` saves each case at once and goes on after a stop. It was stopped and started again, and the laptop slept for almost seven hours. The three cases that were running at that time were repeated and gave the same result. The first 264 cases ran with up to three workers at the same time, the last 16 with one.

## Honest firms that look guilty

Of 300 random groups of three honest firms that trade with each other all year:

| Payments each way in a year | Looks like an equal circle (CRITICAL) | Only looks like a shrinking circle (HIGH) |
|---|---|---|
| 2 | 1 | 1 |
| 4 | 3 | 2 |
| 8 | 14 | 3 |
| 12 | 35 | 3 |
| 24 | 102 | 24 |

With four firms in a ring: 5 and 3 of 300 at 24 payments, 1 or fewer below that. So three firms that really trade in a triangle every two weeks are often flagged. The officer sees each payment and can send the case back.

**The three payments shown can be the wrong ones.** This happens when three firms trade a lot and also send money in a circle. With 24 payments a year from each firm to the next, the search named at least two of the three planted payments in only 209 to 236 of 300 groups. In the others, payments that fit by chance were used first. So the officer may be shown the wrong three payments. The numbers are in `circle_false_alarms.md`.

Since 31 December 2026 the closest trip of a circle is shown first. This helps mainly when the amounts in the circle are equal. When each firm keeps a part, the first trip is still wrong about half the time at 24 payments a year. The numbers are in `circle_first_trip.md`.

The hint for a single account ("ask for the bank statements of both") came up in 17 of 300 honest firms with 5 one-off buyers and 5 one-off suppliers a year, and in 52 of 300 with 10 and 10. It pointed at the right two payments in 89 to 99 of 100 circles of 3 lakh, and in 2 to 4 of 100 of 60,000 rupees.

## Why we don't compare GST and bank by quarter

In a simulation of 1,000 firms, a 10% limit on each quarter shows a credit made bigger by 3 lakh in 92% to 96% of cases. It also flags 32% to 79% of honest firms whose customers pay up to 30, 60 or 90 days late. The yearly comparison flagged almost none of them. We keep the yearly one.

## The second GSTR-3B layout has no total to check

We read two layouts of the GST return. The first one prints a total of the taxable values, so a changed value does not add up and we notice it. The second one looks like the public form, and that form prints no such total. If somebody changes a taxable value there, nothing inside the return shows it.

The taxes are different: this layout prints them twice, so a tax changed in one place is noticed. The sales in the return are also compared with the bank statement, but the policy allows a difference of 10%.

## A bank statement used in another case (25 December 2026)

The Tools tab warns when another case already holds the same bank statement. It is a read: a warning that names the other case, no grade changes and nothing blocks. The existing `DOC_DUPLICATE` code (severity INFO) is untouched, because `contracts/` is closed.

Checked: the same file hash in another case, and a statement saved again as another file (last four digits, bank, period and the first and last five rows all equal). Since H5 (decision 121) also an edited copy: the same bank and last four digits, at least ten rows in each, and at least 90% of the rows of the longer one the same in date, direction and amount (`NEARLY_SAME`). 50 different made-up statements from `synthetic/lab/make.py`, each in a case of its own, gave no warning, and no two of them are nearly the same even when the bank and the last four digits are not looked at; the same made-up statement saved twice was found.

What it does not find:

| Case | Why |
|---|---|
| A copy with more than a tenth of its rows changed, added or left out | below 90% the rows are not nearly the same. One changed number, one row left out or a changed period is found as `NEARLY_SAME` |
| A repeat with another bank name or other last four digits | both must be equal; an honest customer of the same bank in the same year differs in the rows, but a forger who edits the bank or the account number is not found |
| A copy with a changed date on most rows | the date is part of each row that is compared |
| A statement with fewer than six rows | too thin to tell from another; only the same file hash is found. `NEARLY_SAME` needs ten rows in each statement |
| A statement of a case that was removed | left out on purpose: a removed case is not shown anywhere |
| A paper removed from a case | the store has no such state; only a whole case can be removed |

## A second GST return or KYC record (26 December 2026)

A bank statement had a problem: chance could decide which of two was read (decision 110). We tried the same with a GST return and a KYC record, with real PDF files, the real worker and both orders of upload: first a paper of another company, then the right one, and the other way round.

**Chance never decides here.** No paper wins, whichever came first:

| Sent twice | What the app does | The case |
|---|---|---|
| KYC record | uses neither of the two | blocked, no grade |
| GST return for the same months | compares neither with the bank; a wrong name on either one still counts | blocked |

**What the officer must do:** start a new case. The right paper does not take the place of the wrong one, also when it is sent later. Since 26 December (decision 113) the case page says it in one sentence: "This case has two KYC records and the app can't know which one is right, so please start a new case with only the right one." Both papers stay in the list of documents and can be opened. Replacing a paper is not built, by decision: it says whose identity counts.
