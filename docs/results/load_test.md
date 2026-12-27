# Load test and restart test

Synthetic data only. Everything here was measured on one laptop. It says how this app behaves there, not how a server of a bank would behave.

## How many people can read at the same time

Run on 27 December 2026 with `benchmarks/load/run.py`, 15 seconds for each line. The database has 203 cases: the three demo cases and 200 without papers. Every user asks for one page after the other without a pause: the case list, a case, its review, its workflow or the Desk. Real people pause, so 50 users here ask for much more than 50 people would.

Computer: AMD Ryzen 5 3450U, 8 threads, 2.8 GB of memory for Linux, WSL2, Python 3.12.16. One API process, SQLite, asked from the same computer.

| Users | | Per second | p50 ms | p95 ms | p99 ms | Errors |
|---|---|---|---|---|---|---|
| 1 | before | 41 | 15 | 73 | 107 | 0% |
| 1 | now | 60 | 12 | 45 | 52 | 0% |
| 10 | before | 3 | 772 | 13199 | 13842 | 0% |
| 10 | now | 36 | 42 | 1215 | 1711 | 0% |
| 25 | before | 3 | 2154 | 27139 | 28496 | 0% |
| 25 | now | 26 | 189 | 3723 | 5340 | 0% |
| 50 | before | 3 | 4297 | 30909 | 32143 | 10.2% |
| 50 | now | 26 | 780 | 5863 | 9190 | 0% |

p50 means that half of the answers were faster than this, p95 that 95 of 100 were.

**What was slow.** The case list read every case to show one page of them. The Desk makes hundreds of small reads, and when several Desks were read at once the threads held each other up: 1.6 Desks per second with ten at once, 31.6 with ten in a row.

**What changed.** The list reads only the rows of its page. The Desk skips cases that were never analysed, and one Desk is read at a time. No figure on a page changed.

**What it does not show.**

- One run for each line. The numbers move from run to run.
- Reading only. Uploads and analyses were not part of it. One worker analyses one case at a time.
- With 50 users the Desk is still slow: half of its answers took more than 4.5 seconds.
- Nothing was tested with more than 50 users, with more than one API process, or over a real network.

## What is left after a crash

Run on 27 December 2026 with `benchmarks/load/restart_check.py` on the running demo app. The programs were killed with SIGKILL, so they could not tidy up.

| Killed | What we saw |
|---|---|
| The API and the worker while a case was analysed | Docker started both again, once each. The API answered after 30 seconds. The job finished on its second attempt after 93 seconds. There was one run, the case never looked decided, and nobody had decided anything. |
| The API in the middle of an approval | The officer got no answer and nothing was stored. The same request sent again gave the approval, and once more gave the same answer. A new request for the same case was refused. In the end there was one decision and one ledger line, and the audit trail of 57 lines was unbroken. |

**What it does not show.**

- Docker starts a program again at most five times, and only after a crash. After a stop, or a restart of the computer, somebody has to start the app.
- Everybody has to sign in again after a restart of the demo app.
- A broken disk or a power cut was not tested. For a lost database see `docs/runbooks/backup.md`.
