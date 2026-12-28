# Independent document benchmark (14 cases): WORKING

Owner: Sathwik (night build S2, 28 Dec 2026). Synthetic data only.

Built by the same team. Constructed documents, not real bank files. 14 cases is a small sample.

## Why

Every earlier result came from our own generator, whose renderers were written next to the parsers. These 14 cases
are drawn by `documents.py` with its own layouts, so a result here does not depend on the generator's choices.

## What is independent, and what is not

- `documents.py` imports nothing from `synthetic.renderers`, `synthetic.generator`, `synthetic.lab` or
  `synthetic.scenarios`, and neither does `run.py` (`tests/benchmarks/test_independent.py` fails if they do).
- Its own layouts: a bank "statement of account" with its own column set (Txn Date, Value Date, Transaction Details,
  Reference No, Debit (INR), Credit (INR), Balance (INR)), its own narration formats, account block and summary; a
  ruled form for KYC, Udyam, bureau and application; its own page order and fonts for the financial statements and
  the GSTR-3B.
- Shared, as any outside document would have to share it: the title lines and field labels the parsers document,
  and the column names Indian banks print. The KYC, Udyam, bureau, application, financial-statement and GSTR-3B
  readers accept only our own labels, so these cases cannot test a foreign layout of those papers.
- The same team wrote both sides. That is the main limit, and it is said in every result.

## Order of work (the proof that answers were not fitted)

1. `expected.json` was committed alone (commit `3c5ca15`) before any document of this folder existed or ran.
2. `documents.py`, `run.py` and the tests were committed next (commit `1fb73e5`).
3. Then the first run. An expectation is never edited to match a result; a disagreement gets a note in
   `notes.md`, which `report` copies to the end of `docs/results/independent_benchmark.md`.

Before the first run, only the honest case H1 was read by the parsers on their own, to check that the drawing code
makes readable papers (the narration test checks the party names). No fraud, changed-paper or safety case was looked
at before the run.

## Run

```bash
python -m benchmarks.independent.run run data/independent-run1     # one JSON line per case
python -m benchmarks.independent.run report data/independent-run1 <commit>
# a later run goes next to the first one, which is kept:
python -m benchmarks.independent.run run data/independent-run2
python -m benchmarks.independent.run report data/independent-run2 <commit> \
    docs/results/independent_benchmark_run2.md benchmarks/independent/notes_run2.md
```

Each run uses a new database in a temporary folder. Every paper goes through the real upload (session, chunks,
finalise) and the real worker, as an officer's upload would.

## The rules for "right" (from expected.json)

- `LEFT_ALONE`: every paper is read (PARSED or PARTIAL) and the Fraud agent raises no HIGH or CRITICAL finding.
- `CAUGHT`: one of the case's codes is among its findings or objections.
- `REFUSED`: the paper is refused with E-ING-004 and no bank statement is stored: nothing is guessed from it.
- `NOT_PASS`: the named policy rule does not pass.

C3 (a raised credit with every later balance corrected) is a case we expect to miss. S2 (four months of statements)
depends on Saket's change and is run and listed but not scored until that change is merged. It was merged in
#442; `run.py` lists it in `LANDED`, and from run 2 on S2 is scored by the same rule. `expected.json` is unchanged.

## Runs

| Run | Code | Right | Report |
|---|---|---|---|
| 1 | `1fb73e5` | 11 of 13 scored (S2 pending); H4 ended in `AGENT_FAILED` | `docs/results/independent_benchmark.md` |
| 2 | `integration` `6dc8318` (with #442 and #443), runner from `639f2e3` | 12 of 14; H4 finishes | `docs/results/independent_benchmark_run2.md` |
| 3, final | `integration` `82e7af9` (after the last merge, #454), the same commit as the final 280 cases | 12 of 14; the same as run 2 | `docs/results/independent_benchmark_run3.md` |
