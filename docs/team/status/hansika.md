# Hansika: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

### Hansika, Mon 7 Dec 2026 13:15 IST
Done (branches; PR numbers are Nikhil's to read from GitHub, I cannot see them):
- W2-HK-01 checklist and acknowledgement. The acknowledgement block I first wrote into BOARD.md section 9 (branch `docs/hansika-week2-ack`, never pushed) is superseded by this file and must not be merged.
- W2-HK-02 child-process runner: `feat/hansika-ingestion-child-runner`, commits `f1ed6d0` and, after Nikhil's review, `0a01d80` (exact module-name allow-list, fixed child PATH, Linux-only skip, process-group and zombie tests).
- W2-HK-03 bank statement renderer, one layout, four variants: `feat/hansika-bank-renderer`, `fbda2cb`.
- W2-HK-04 bank statement core (amounts, dates, balance check, parser): `feat/hansika-bank-parser-core`, `015273c`, stacked on HK-03.
- W2-HK-05 layout profiles and the generic fallback: `feat/hansika-bank-profile-fallback`, `bf622d2`, stacked on HK-04.
Evidence (real lines, dev container, each on its own branch):
- HK-02 after `0a01d80`: `make check`: All checks passed; mypy "Success: no issues found in 184 source files"; "Contracts: 5 kept, 0 broken."; 2522 passed, 1 xfailed. `tests/ingestion/child`: 80 passed. Ingestion + intake coverage 100 % line and branch (509 statements, 104 branches).
- HK-05 `bf622d2`: `make check`: 2617 passed; `tests/ingestion` + `tests/intake`: 418 passed; coverage 100 % (837 statements, 216 branches). Generic fallback on the S4 corpus: 33 of 33 accepted, 2,847 rows, 0 wrong rows; tampered or deleted statements refused every time.
In progress: W2-HK-06 (plan below).
Blocked: none. `ctx.ingest` is not wired in the orchestrator (R-HK-01); fallback: in-memory ports in my tests.
Next: W2-HK-06 part 1.
Requests: R-HK-01 (Nikhil, open). R-HK-02 (Rishith, open). New R-HK-04 (Nikhil): the worker container needs an init process (compose `init: true`); in the dev container pytest is PID 1 and a killed grandchild stays a zombie until reaped. New R-HK-05 (Nikhil): the generator gives the first transaction of a statement the evidence id `...:T:p001:r000`, but `contracts/ids.py` says kind T rows are 1-based; I build to the contract and need to know which one the fixtures will follow.
Risks: HK-02, 03, 04 and 05 are stacked unmerged PRs; if review asks for changes low in the stack, the ones above need a merge. W2-HK-06 plus the parser guide are 2.0 days in a 2.0 day tail.
Not verified: the Linux-only skip path of the child-runner tests was written but not run on Windows. Nothing run against a real worker, because `ctx.ingest` is not wired.

## Plan: W2-HK-06 evidence builder, persistence, real Intake agent (written Mon 7 Dec 2026 13:15 IST)
Board 6.3: evidence builder due Fri 11 Dec, Intake agent may finish Mon 14 Dec (tell Nikhil by Wed 9 Dec 18:00 if so). Acceptance also: a case with no applicant bank statement ends INCONCLUSIVE or blocked and never reaches AWAITING_APPROVAL. All parts are tested against in-memory implementations of the ports (`IngestionWriter`, `OriginalFileStore`, `CaseReader`) until Nikhil wires the real ones.

| Part | What | Test, done when | Size |
|---|---|---|---|
| 1 | Evidence builder: the five id functions built only with `contracts.ids.make_ev_id`; page 0 only for whole-document evidence; T and R ordinals 1-based per page | Every id round-trips through `parse_ev_id`; same input gives the same id; page 0 and row 0 rules enforced; the placeholder `NotImplementedError` tests are replaced (the functions are implemented, so those tests no longer apply) | 0.25 d |
| 2 | `ParsedBankStatement` to contract `BankStatement` and `Evidence` rows (P per page, T per transaction), with the caller-supplied identity (statement id from the document's short hash, holder key, role, account type, account hash). No real account number is hashed (J2 gate) | The converted statement validates against the contract and passes its own validators; ids equal what part 1 gives; a balance break stays visible; nothing is corrected | 0.5 d |
| 3 | `IngestionService.ingest_case` through the ports: read originals, run validate and parse in the child runner, write rows first and `mark_document_done` last, skip documents already done for the run | Same PDF ingested twice: same ids and zero extra writes; a failure after the rows and before the checkpoint re-parses and upserts with no change; a failed document does not stop the others | 0.5 d |
| 4 | The real Intake agent (`IS_STUB = False`) through `ctx.ingest` only: `DOC_MISSING`, `DOC_TYPE_UNCERTAIN`, `DOC_DUPLICATE`, `EXTRACTION_FAILED`, `BALANCE_BREAK`, `PERIOD_GAP` (document type and the missing period, per BOARD 7.1); status `ok` or `inconclusive`; never raises; imports no store, llm or orchestrator module | A case with no applicant bank statement is `inconclusive` with `DOC_MISSING`; a failed document is named, not hidden; scenarios A, B and C walk the agent with a fake ingest port; the agent never raises on any report | 0.5 d |
| 5 | Replay, concurrency and the end-to-end check through the real graph with the fake ingest port | A case with no applicant statement never reaches AWAITING_APPROVAL (needs the graph; if it needs a file outside my directories, I ask); `make check` green | 0.25 d |

### Hansika, Mon 7 Dec 2026 (W2-HK-06 slice, branch `feat/hansika-evidence-builder`, commits `f97b500`, `5774996`, `0279adb`, `4e05d3d`, `23fc9fb`)
Done: W2-HK-06 parts 1 to 5, in review once pushed. #105, #106 and #110 are merged; the child runner (#85) is still open and this branch contains it.
- Part 1 evidence builder: five id functions on `make_ev_id`, 1-based T, R, F and S ordinals.
- Part 2 `parse_bank` child task, strict `StatementReport`, and `bank_evidence.to_bank_statement` (contract `BankStatement` plus P and T evidence, identity supplied by the caller, account hash never computed).
- Part 3 `IngestionService` for bank statements (rows first, checkpoint last, a failed document never stops the others).
- Part 4 the real Intake agent (`IS_STUB = False`). Follow-ups from the #106 review done: both `type: ignore` lines in the parser removed, and a test that `parse_bank_statement` never raises on garbage, an empty page or a truncated PDF.
- Part 5 graph-level tests.
Evidence (real, dev container): `make check`: All checks passed; mypy "Success: no issues found in 192 source files"; "Contracts: 5 kept, 0 broken."; 2860 passed, 2 xfailed. `make test-module M=ingestion`: 583 passed. `make test-module M=intake`: 20 passed, 1 xfailed. Coverage of `saakshya.ingestion` and `saakshya.agents.intake`: 100 % line and branch (1521 statements, 360 branches). Scenarios A, B and C still reach AWAITING_APPROVAL with the real Intake registered (T-INT-21).
In progress: nothing open on HK-06 except review.
Blocked: acceptance item "a case with no applicant bank statement never reaches AWAITING_APPROVAL" is NOT met, and the cause is not in my directories. Measured through the real graph: scenario A with its statement removed gets a HIGH `DOC_MISSING` finding and an inconclusive Intake, and still reaches AWAITING_APPROVAL. Written as a strict expected failure (`tests/intake/test_intake_graph.py`, T-INT-23); it flips when the routing exists.
Next: parser guide (R-HK-03, due Tue 15 Dec), then Week 3 W3-HK-01 scanner after the Wed 16 Dec planning.
Requests: R-HK-01 (Nikhil, open): wire `ctx.ingest`; until then the agent reports `INGESTION_NOT_WIRED`. R-HK-04: compose `init: true`. R-HK-05: fixtures use 0-based T rows, the contract says 1-based (I build to the contract). NEW R-HK-06 (Nikhil): (a) who supplies holder key, holder role, account type and account hash for a statement at run time, since `Document` carries none of them (the Week 3 upload slot, W3-HK-02); (b) a read of the document checkpoint so the service can skip finished documents. NEW R-HK-07 (Nikhil): route a case with a HIGH MISSING Intake finding such as `DOC_MISSING` to NEEDS_DOCS or block it, so it never reaches AWAITING_APPROVAL.
Risks: the real Intake reports `INGESTION_NOT_WIRED` on every fixture case until R-HK-01 lands, so scenarios A, B and C show an inconclusive Intake in the demo path; BOARD 8.6 asks for the real Intake through `ctx.ingest` by G2b (Tue 15 Dec).
Not verified: nothing run against a real worker or the real store writer for ingestion (no store implementation of `IngestionWriter` exists); the service is tested against in-memory ports. The Linux-only skip path for the child tests was not run on Windows.
