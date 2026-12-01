# Decisions Log

New decisions made during Week 1 that are not already covered by D1–D17 in the approved
architecture. Approved-decision changes are stop-and-ask; this log is for additions within
already-delegated authority (`WEEK01_PLAN.md` §8).

## 2026-12-01 — W1-04 contracts v0.1

1. **`MetricStatus` has a single definition, in `contracts/enums.py`.** The master prompt
   (`NIKHIL_WEEK01_MASTER.md` 7.2) mentions it both in `enums.py` (#3) and `money.py` (#2);
   `enums.py` wins. `money.py` does not define or re-export it. (Nikhil's explicit instruction.)

2. **`CaseId`/`DocId`/`RunId`/`JobId` format: standard UUID4 string, lowercase.** Neither the
   architecture doc nor the master prompt specifies an exact format for these four — only
   "strings with regex validation" — unlike `EvidenceId`, which is exact and architecture-mandated.
   UUID was chosen as the simplest standard option requiring no new registry or sequence
   generator. This is a v0.1 proposal, not an architecture decision; revisit if a human-readable
   or prefixed form is wanted before v1.0 freeze.

3. **`errors.py`'s `ERROR_CATALOGUE` is populated only with the four `E-DEC-*` codes the master
   prompt actually names** (stale approval, open critical objection, role not allowed, duplicate
   idempotency key). The other prefixes it lists (`E-UPL-*`, `E-PRS-*`, `E-ORC-*`, `E-STO-*`,
   `E-LLM-*`, `E-POL-*`) are reserved namespaces with no concrete first member specified anywhere;
   this was not invented. Add codes under those prefixes, with their owning task, as each area is
   built (ingestion, orchestrator, store, LLM, policy).

4. **`codes.py`'s `CLAIM_CODES` and `RULE_CODES` registries are empty; `OBJECTION_CODES` has only
   `AGENT_FAILED`.** No starter list for claim or policy-rule codes exists anywhere in the
   architecture or master prompt, and `AGENT_FAILED` is the only objection code the master names
   explicitly (as the one "structural" code allowed without `ev_ids`). `validate_code` therefore
   returns `False` for every other claim/rule/objection code until the owning teammate (Saket)
   submits a CCR — fail-closed by design.

5. **`parsed.py` fields are PROVISIONAL pending Hansika's CCR-001.** CCR-001 had not been
   submitted (`docs/contracts/requests/` is empty) as of drafting. Per Nikhil's explicit
   instruction, v0.1 does not wait for it: `parsed.py` is implemented from the master spec as
   given, with every model's docstring marked "PROVISIONAL until CCR-001 and Hansika's parsers
   are reviewed." Expect field changes in W1-05 once CCR-001 arrives.
