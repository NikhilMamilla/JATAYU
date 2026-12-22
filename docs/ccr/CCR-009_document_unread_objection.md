# CCR-009: an overridable objection for a document that was uploaded but not read
Requested by: Nikhil   Date: Tue 22 Dec 2026   Needed by: the contract change after gate G4 (Fri 25 Dec 2026); the rule is built after it

Status: **DRAFT, PROPOSED (Tue 22 Dec 2026).** Nothing under `contracts/` is changed by this file. The code name `CHK_DOCUMENT_UNREAD` was fixed by DECISIONS_LOG entry 72 and the timing by entry 83. Nikhil approves it by merging the PR that carries this file.

Source: hardening item 41 (`docs/architecture/HARDENING_LIST.md`), with its parse-failure trace on `integration` b898360 (Mon 21 Dec 2026).

## What I need changed in contracts
1. One new objection code in `OBJECTION_CODES` (`src/saakshya/contracts/codes.py`, line 149 on `integration` 6446bd9): `CHK_DOCUMENT_UNREAD`.
2. `CONTRACT_VERSION` 1.4.0 to 1.5.0 (CCR-008 bumped 1.3.0 to 1.4.0 for the same kind of change, one objection code).
3. No new finding code, severity, enum value, field or error code. The approval gate keeps E-DEC-002 for an open objection and E-DEC-007 for APPROVE after an answered OVERRIDABLE objection without a reason.

## Why (which requirement / failure mode)
A document that was uploaded but could not be read is listed in Intake's `missing` as `DOCUMENT_NOT_READ:<doc_id>` (`agents/intake/agent.py:54`, constant `NOT_READ_PREFIX`) when it is FAILED, REJECTED or NEEDS_PASSWORD. That makes Intake INCONCLUSIVE and adds a HIGH finding with basis MISSING. Nothing at the gate reads Intake's status or that finding, so whether the case is blocked depends on what else the missing document feeds (the same gap as items 1 and 38). The trace of item 41, per document family:
- GST return failed: `BANK_TO_GST_RATIO` INCONCLUSIVE, so HARD `CHK_AGENT_INCONCLUSIVE` and `CHK_GST_MISSING`; APPROVE refused.
- Financial statements failed: `DSCR` INCONCLUSIVE, so HARD `CHK_AGENT_INCONCLUSIVE` plus `CHK_POLICY_HARD`; APPROVE refused.
- Applicant bank statement failed: the case goes to NEEDS_DOCS and never reaches the gate.
- Bureau report failed: a HIGH MISSING finding and no objection; APPROVE succeeds (POL-BUR-001 and POL-BUR-002 are SOFT with `on_unknown: WARN`). KYC, Udyam and loan application failed: the same finding, blocked only because their policy rules go UNKNOWN and fail closed.

So the block exists only through a downstream metric or policy rule, and an unreadable bureau report is visible as a finding while nothing asks the officer to look at it.

## Proposed type or signature
| Item | Proposal |
|---|---|
| Code | `CHK_DOCUMENT_UNREAD`, added to `OBJECTION_CODES` and to the Challenger's Layer-1 `CHECKLIST_CODES`. A model item may carry only `LLM_ADVISORY`, so a model can never raise it |
| Fires on | one objection per `DOCUMENT_NOT_READ:<doc_id>` entry in an Intake output's `missing` of the current run |
| Does not fire on | a document that was read; `SCAN_NOT_COMPLETE:<doc_id>` entries (those stay with `CHK_SCAN_SIGNAL`, CCR-008, so one document never raises two objections for one cause); an Intake output that is not of the current run |
| Class | OVERRIDABLE (`BlockerClass.OVERRIDABLE`), origin RULE, so `objection_blocks_approval` (`contracts/review.py:32`) applies |
| Severity | HIGH, the severity of the Intake finding for the failed extraction |
| Owner agent | INTAKE; raised by the Challenger |
| Evidence | the Intake finding's own evidence ids for that document |
| Id | deterministic from (case, run, code, document id), so a replay writes nothing new |
| Text | fixed sentence, no document text: "A document was uploaded but could not be read; an officer must review it before approval." |

## Effect on the approval gate
- An OPEN `CHK_DOCUMENT_UNREAD` blocks APPROVE with E-DEC-002, exactly like `CHK_SCAN_SIGNAL`.
- The officer answers it in writing; it becomes CLEARED. APPROVE then needs `reason_text` (E-DEC-007). REJECT and SEND_BACK are never blocked.
- No HARD rule and no policy rule changes. `CHK_AGENT_INCONCLUSIVE` reads INCONCLUSIVE mandatory metrics, not an agent's status, so an INCONCLUSIVE Intake does not raise it a second time for the same document (CCR-008 addendum, same reading).
- A case that stops at NEEDS_DOCS (applicant bank statement) never reaches the Challenger; that path is unchanged.

## Tests (written first)
1. An Intake output with one `DOCUMENT_NOT_READ:<doc_id>` raises exactly one `CHK_DOCUMENT_UNREAD`: OVERRIDABLE, HIGH, origin RULE, citing the finding's evidence ids.
2. Two such entries raise two objections with different ids; none raises none.
3. A `SCAN_NOT_COMPLETE:<doc_id>` entry raises no `CHK_DOCUMENT_UNREAD`; a document with both entries raises one of each.
4. The objection id is the same on a replay (no new row, no `RECORD_REPLACED`).
5. Approval: open objection, APPROVE refused E-DEC-002; answered, APPROVE without a reason refused E-DEC-007; with a reason, APPROVED. REJECT allowed throughout.
6. The model allowlist test (T-CHL-46, one case per registered objection code) covers the code once it is registered: a model item carrying it is refused.
7. Contract snapshot and registry tests updated (`OBJECTION_CODES` count, `CHECKLIST_CODES` count, `CONTRACT_VERSION`).
8. A failed bureau report through the real graph (the case that has no downstream block today) has one `CHK_DOCUMENT_UNREAD` and is refused E-DEC-002 until answered; scenarios A, B and C raise none.

## Who else is affected
- Nikhil: the contract change and Tier 1 review.
- Saket: the checklist rule in `agents/challenger/checklist.py` and its tests.
- Hansika: Intake's `missing` entries are unchanged; she confirms test 8's failed-document setup.
- Rishith: the web shows the objection like any OVERRIDABLE objection; no new screen.
- DEMO_SCRIPT and deck: unread-document blocking is PLANNED until this is built.

## Not decided here
Whether a document that failed to parse because of a scan problem should raise only `CHK_SCAN_SIGNAL` (this draft says yes: no second objection for the same cause). Line numbers above were read on `integration` 6446bd9 and are re-checked when the rule is built.

## Nikhil's decision (accepted / changed / rejected) and date
Pending. The code name and the timing are already ruled (DECISIONS_LOG 72 and 83); the contract change itself is accepted when this CCR is merged.
