# CCR-008: an overridable objection for scanner findings at MEDIUM or above
Requested by: Nikhil   Date: Mon 21 Dec 2026   Needed by: Wed 23 Dec 2026 (implementation by Hansika and Saket)

Status: **APPROVED 21 Dec 2026 (Nikhil, merged via #288).** The addendum below (scan failure or incomplete scan) is PROPOSED in the PR that adds it. Nothing under `contracts/` is changed by this file. CCR-007 (`POL-FRD-001` into `RULE_CODES`) has its own file, `CCR-007_pol_frd_001_rule_codes.md`.

Source: hardening item 39 (`docs/architecture/HARDENING_LIST.md`), approved Mon 21 Dec 2026 (DECISIONS_LOG entry 62).

## What I need changed in contracts
1. One new objection code in `OBJECTION_CODES` (`src/saakshya/contracts/codes.py`, line 148 on `integration` ab57b29): `CHK_SCAN_SIGNAL`.
2. No new finding code, severity, enum value, field or error code. The approval gate keeps its error codes: E-DEC-002 for an open objection, E-DEC-007 for APPROVE after an answered OVERRIDABLE objection without a reason.

## Why (which requirement / failure mode)
Today none of the four scanner finding codes can stop an approval (read on `integration` a3058fe, item 39):
- The scanner never emits CRITICAL. Hidden-text rules are MEDIUM (`ingestion/scan/hidden.py:129`), invisible text over an image is LOW (`hidden.py:145`), zero-width or mixed-script text is LOW (`scan/document.py:85`). `TAMPER_METADATA` is LOW (`scan/structure_signals.py:233,264,278`). `ACTIVE_CONTENT` is MEDIUM for a JavaScript action (`structure_signals.py:140`) and LOW for an embedded file (`structure_signals.py:189,205`). `INJECTION_PHRASE` is LOW (`scan/document.py:74`, `structure_signals.py:169`).
- Intake gives each grouped finding the highest severity of its signals (`agents/intake/agent.py:173`).
- `CHK_CRITICAL_FINDING` fires only for CRITICAL (`agents/challenger/checklist.py:155`). So a document with white-on-white text reaches the officer as a MEDIUM finding and nothing asks them to look at it before approving.

The ruling: a scanner finding at MEDIUM or above raises an OVERRIDABLE objection. The officer must read it and answer it in writing; the case is then approvable, and the approval must carry a reason. A LOW finding stays a visible finding only.

## Proposed type or signature
| Item | Proposal |
|---|---|
| Code | `CHK_SCAN_SIGNAL`, added to `OBJECTION_CODES` and to the Challenger's Layer-1 `CHECKLIST_CODES`. A model item may carry only `LLM_ADVISORY` (#261), so a model can never raise it |
| Fires on | each OPEN Intake finding with code in `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` and severity MEDIUM or HIGH |
| Does not fire on | LOW or INFO; CRITICAL (that stays `CHK_CRITICAL_FINDING`, HARD for these four codes, unchanged, so one finding never raises two objections); any other finding code; a finding that is not OPEN |
| Class | OVERRIDABLE (`BlockerClass.OVERRIDABLE`), origin RULE, so `objection_blocks_approval` (`contracts/review.py:32`) applies |
| Severity | the finding's severity (MEDIUM or HIGH) |
| Owner agent | INTAKE (the finding's agent); raised by the Challenger |
| Evidence | the finding's own evidence ids (kind S) |
| Id | deterministic from (case, run, code, finding id), like the other checklist objections, so a replay writes nothing new |
| Text | fixed sentence, no document text: "A document scan found {code}; an officer must review the document before approval." |

Severity mapping (what the scanner emits today):
| Finding | Today's severity | Objection |
|---|---|---|
| HIDDEN_TEXT (off-page, clipped, tiny, squeezed, low contrast, covered, invisible not over an image) | MEDIUM | yes |
| HIDDEN_TEXT (invisible over an image; zero-width or mixed script) | LOW | no |
| TAMPER_METADATA (all kinds) | LOW | no |
| ACTIVE_CONTENT, JavaScript action | MEDIUM | yes |
| ACTIVE_CONTENT, embedded file | LOW | no |
| INJECTION_PHRASE | LOW | no |

## Effect on the approval gate
- An OPEN `CHK_SCAN_SIGNAL` blocks APPROVE with E-DEC-002 (`store/decisions.py:187`), exactly like `CHK_GST_MISSING` today.
- The officer answers it in writing; it becomes CLEARED. APPROVE then needs `reason_text` (E-DEC-007, `store/decisions.py:203-213`). REJECT and SEND_BACK are never blocked.
- No HARD rule changes, no policy rule changes, no change to `objection_blocks_approval`.
- Scenario C: once its scan signal reaches the graph (hardening item 32), C is not approvable until the officer answers the objection. Until item 32 lands the seeded C stores no scan signal, so the deck says hidden-text blocking is PLANNED on seeded data.

## Tests (written first)
1. A MEDIUM `HIDDEN_TEXT` finding raises exactly one `CHK_SCAN_SIGNAL`: OVERRIDABLE, severity MEDIUM, origin RULE, citing the finding's S evidence ids.
2. A LOW finding of each of the four codes raises none.
3. A HIGH finding raises one, severity HIGH.
4. A CRITICAL `HIDDEN_TEXT` raises `CHK_CRITICAL_FINDING` (HARD) and no `CHK_SCAN_SIGNAL`.
5. A finding that is not OPEN raises none; a MEDIUM finding of another code (for example `BALANCE_BREAK`) raises none.
6. The objection id is the same on a replay (no new row, no `RECORD_REPLACED`).
7. Approval: open objection, APPROVE refused E-DEC-002; answered, APPROVE without a reason refused E-DEC-007; with a reason, APPROVED. REJECT allowed throughout.
8. The model allowlist test (T-CHL-46, one case per registered objection code) covers `CHK_SCAN_SIGNAL` once it is registered: a model item carrying it is refused.
9. Contract snapshot and registry tests updated for the new code (`OBJECTION_CODES` count, `CHECKLIST_CODES` count).
10. After item 32: scenario C through the real graph has one `CHK_SCAN_SIGNAL` and is refused E-DEC-002 until answered; A has none.

## Who else is affected
- Nikhil: the contract change (one code in `OBJECTION_CODES`, snapshots), Tier 1 review.
- Saket: the checklist rule in `agents/challenger/checklist.py` and its tests (1 to 8).
- Hansika: no Intake change is needed for the rule itself; she owns the scanner severities and test 10's seeded path with Nikhil (item 32).
- Rishith: the web shows the objection with its class and an answer box, as for any OVERRIDABLE objection; no new screen.
- Sathwik: the accuracy report does not score objections; no change.
- DEMO_SCRIPT and deck: case C wording, and the DEV ONLY label of the demo objection (hardening item 40).

## Addendum (Mon 21 Dec 2026): a failed or incomplete scan raises the same overridable objection
Closes hardening item 38(b). Item 38(a) (Intake adds the scan issue to `missing`) stays with Hansika and is not part of this CCR.

**Problem.** A scan that crashes, reports `incomplete`, or drops signals past the row limit becomes an `EXTRACTION_FAILED` ingestion issue (`ingestion/service.py:297-312`). Intake turns it into a HIGH finding with basis MISSING (`agents/intake/agent.py:142`). Nothing reads that finding at the gate: `CHK_AGENT_INCONCLUSIVE` reads only INCONCLUSIVE mandatory metrics (`agents/challenger/checklist.py:190-204`), not an agent's status or a finding. So a case whose scan did not finish can be approved with no objection.

**Ruling (item 38(b), decided as an overridable objection, not a HARD rule).**
| Item | Proposal |
|---|---|
| Code | the same `CHK_SCAN_SIGNAL`; no second code, no new finding code |
| Also fires on | each OPEN Intake `EXTRACTION_FAILED` finding whose `stage` is the scan (a failed or incomplete scan, or signals dropped past the row limit) |
| Does not fire on | an `EXTRACTION_FAILED` finding of another stage (a document that failed to parse is still the item 1 gap, not decided here); a finding that is not OPEN |
| Class | OVERRIDABLE, origin RULE, severity = the finding's (HIGH) |
| Evidence | the finding's own evidence ids |
| Id | deterministic from (case, run, code, finding id), as above |
| Text | fixed sentence, no document text: "A document scan did not finish; an officer must review the document before approval." |

**No new HARD rule.** `CHK_AGENT_INCONCLUSIVE` and every policy rule are unchanged. The officer reads the document, answers the objection in writing, and APPROVE then needs `reason_text` (E-DEC-002, then E-DEC-007). REJECT and SEND_BACK are never blocked.

**Tests (written first, added to the list above).** A scan that crashes, a scan reporting `incomplete`, and signals dropped past the row limit each raise exactly one `CHK_SCAN_SIGNAL` and APPROVE is refused E-DEC-002; a clean, complete scan raises none; an `EXTRACTION_FAILED` finding of another stage raises none; replay writes nothing new; a model item carrying the code is refused (T-CHL-46).

**Not decided here.** Whether a document that failed to parse (not a scan failure) also raises an objection. The registry and snapshot tests change once, with the first CCR-008 code.

## Nikhil's decision (accepted / changed / rejected) and date
Ruling recorded Mon 21 Dec 2026 (DECISIONS_LOG entry 62): an OVERRIDABLE objection for scanner findings at MEDIUM or above. The contract change itself is accepted when this CCR is merged; implementation by Wed 23 Dec 2026, otherwise the deck says hidden-text blocking is PLANNED.

**Decision recorded:** APPROVED, Nikhil, 21 Dec 2026, merged via #288 (the main text). The addendum above is approved when this PR is merged.
