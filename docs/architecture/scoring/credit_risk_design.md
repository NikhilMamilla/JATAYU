# Credit-Risk agent design note (agent 4) (v1, Tue 1 Dec 2026)
Owner: Rishith. Code: `src/saakshya/agents/credit_risk/` (identity checks built; agent itself is Week 2).
Scorecard: `docs/architecture/scoring/scorecard_design.md`. Contract needs: CCR-004 items 1-3.
**The Credit-Risk agent is fully deterministic and uses no LLM** (architecture section 7: "narrative only", and the CAM Writer
already writes narrative from claims). It never overrides policy: it produces a grade and identity facts; Policy decides.

## 1. Agent flow (`run(ctx, inp) -> AgentOutput`)
1. **Read** through `CaseReader` (never `store`): `BureauReport` (may be absent), `KycPack`, `UdyamRecord`, `LoanApplication`,
   Cash-Flow metrics (`ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED`, `DSCR`), Fraud metric `BANK_TO_GST_RATIO`
   and open Fraud findings by severity. Only records of the current `run_no`.
2. **Identity checks** (section 2): PAN, GSTIN and Udyam structure; names across application, KYC, Udyam and bureau.
3. **Build facts** for the scorecard (scorecard design section 1). `VINTAGE_MONTHS` is computed from the date of commencement and
   the clock passed in `ctx` (never the system clock). `KYC_MATCH` = 1 / 0 from step 2, or absent when it could not be checked.
4. **Load the scorecard** pinned for the case (text from the orchestrator; `load_scorecard_from_text`); hash must equal the pinned hash.
5. **Score** (`kernel.scoring.score`) -> grade, factors, caps.
6. **Write** through the agent's write facade: `RiskAssessment` (CCR-004 item 1), metrics `KYC_MATCH`, `UDYAM_VALID` (unit BOOL,
   CCR-004 item 2), findings (section 3). Every record cites its evidence ids (F kind for document fields).
7. **Return** `AgentOutput` with status `ok`, `inconclusive` or `failed`; `llm_calls` is always empty.
Idempotent: the same inputs and scorecard give the same records (deterministic ids from case, run and codes). `run` never raises:
any unexpected exception becomes `status=failed` with an error code (the orchestrator's `guarded()` also catches, failure mode 22).
Budget: 2 minutes (`agents_timeout_s.credit_risk: 120`); real work is milliseconds.

## 2. Identity checks (built: `agents/credit_risk/identity.py`, tests `tests/credit_risk/test_identity.py`)
**Canonical form:** surrounding whitespace trimmed, ASCII upper-cased. **Any non-ASCII character makes an identifier invalid**
(a Cyrillic look-alike or a fullwidth digit is reported, never silently repaired). Names are different: NFKC unifies width.

### 2.1 PAN (structure only, no registry lookup)
Pattern `[A-Z]{5}[0-9]{4}[A-Z]`; the **4th character is the holder type**. Only codes confirmed by a public source are accepted:
| Code | Holder | | Code | Holder |
|---|---|---|---|---|
| P | Individual | | T | Trust |
| C | Company | | B | Body of Individuals |
| H | Hindu Undivided Family | | L | Local Authority |
| F | Firm / LLP | | J | Artificial Juridical Person |
| A | Association of Persons | | G | Government |
Sources (checked 1 Dec 2026): Income Tax Department, *FAQs on Permanent Account Number* ("the fourth character of PAN represents
the status of the PAN holder"), https://www.incometaxindia.gov.in/documents/d/guest/faqs-on-permanent-account-number (direct fetch
was refused with HTTP 403; text seen via search results); Protean (PAN service agency), *PAN card number 10 characters meaning*,
https://www.proteantech.in/articles/pan-card-number-10-characters-meaning (full list above, fetched). The 5th character is the
first letter of the surname (individuals) or the entity name; **not used** in the PoC (names vary too much; a possible later signal).

### 2.2 GSTIN (structure only; check character NOT validated)
15 characters: positions 1-2 state code, 3-12 the holder's PAN, 13 entity number (`1-9`, then `A-Z`; never `0`), 14 always `Z`,
15 a check character. Accepted state codes: `01`-`38` and `97` (Other Territory). `99` is rejected for the PoC: sources disagree on
its meaning (Centre Jurisdiction / other country) and it is implausible for an MSME applicant.
**Design constraint:** the PoC's synthetic GSTINs are invented so that they FAIL the real GSTIN checksum (so no real business is
ever implied). Therefore the check character is **not validated** (test T-KYC-11 proves every check character passes the structure
check). **"Checksum validation is a production item"**; the CAM limitation text says so.
Rule: the PAN embedded in the GSTIN must equal the applicant's PAN (`EMBEDDED_PAN_MISMATCH` otherwise).
Sources (checked 1 Dec 2026): GSTIN layout and the fixed `Z`: https://cleartax.in/s/know-your-gstin,
https://razorpay.com/learn/what-is-gstin-all-you-know-about-your-15-digits-gstin ; state codes 01-38 and 97:
https://tallysolutions.com/gst/gst-state-code-list/ , https://cleartax.in/s/gst-state-code-jurisdiction (commercial sources;
the CBIC portal is the authority to confirm in production).

### 2.3 Udyam registration number (format only, no portal lookup)
`UDYAM-XX-00-0000000`: 19 characters = `UDYAM-`, 2 letters (state), `-`, 2 digits, `-`, 7 digits. The meaning of the 2-digit
middle part is not interpreted (sources disagree). `UDYAM-I-` numbers (Udyam Assist platform) are out of scope and rejected.
Source: the official portal's login page asks for "your 19 digit Udyam Registration Number (i.e. UDYAM-XX-00-0000000)",
https://www.udyamregistration.gov.in/Udyam_Login.aspx (checked 1 Dec 2026 via search results). Several commercial sites quote
12 or 16 digits; those contradict the portal and are ignored.
`UDYAM_VALID = 1` only if **every** Udyam check passes: format, name (MATCH with the applicant), PAN (equal to the applicant's), and an
enterprise class present on the record; otherwise `0` with the failing check in `Finding.params.failed_check`.

### 2.4 Names (application, KYC pack, Udyam record, bureau report)
**Normaliser:** NFKC, uppercase, `M/S` removed, punctuation to spaces, honorifics dropped (MR, MRS, MS, MISS, DR, SHRI, SRI, SMT,
KUMARI, MESSRS), a trailing legal form (PVT LTD / PRIVATE LIMITED / LTD / LIMITED / LLP) removed **but remembered**, spaces collapsed.
A name with nothing usable left raises an error, which the agent treats as a **missing** name (never as a mismatch).
**Outcomes** (`compare_names`, symmetric):
| Outcome | When | Consequence |
|---|---|---|
| MATCH | same words in any order, or only spacing differs ("SAI KRISHNA" / "SAIKRISHNA"), legal form equal or present on one side only | none |
| POSSIBLE | initials vs full words ("R. KUMAR" / "RAMESH KUMAR"); one word one letter apart and at least 4 letters long; one extra word; **different legal forms** ("... LLP" / "... PVT LTD") | `KYC_IDENTITY_POSSIBLE` (MEDIUM, OVERRIDABLE): an officer must look |
| MISMATCH | anything else | `KYC_IDENTITY_MISMATCH` (CRITICAL, rule KYC-01) |
**False friends handled:** different people with the same initials ("A. SHARMA" is only POSSIBLE for both "ANIL SHARMA" and
"ARUN SHARMA", and those two are a MISMATCH with each other); one letter apart ("RAMESH" / "RAJESH" is POSSIBLE, never MATCH);
short names one letter apart ("RAM LAL" / "RAVI LAL") are MISMATCH; the same name with a different legal form is POSSIBLE.
POSSIBLE is never upgraded automatically.

### 2.5 Other consistency checks (agent, Week 2)
Date of incorporation / commencement equal across application, KYC and Udyam (`KYC_IDENTITY_MISMATCH` with `field=DOI` if they
differ by more than a day; POSSIBLE if one document only has the year). PAN equal across application, KYC, Udyam and bureau.

## 3. Outputs and codes (aligned with CCR-004)
| Output | Kind | When |
|---|---|---|
| `RiskAssessment` | record | always when the scorecard ran (grade may be INCONCLUSIVE) |
| `KYC_MATCH` | metric BOOL | 1 = all identity comparisons MATCH; 0 = any MISMATCH; INCONCLUSIVE (no value) when a required document or name is missing; POSSIBLE alone keeps 1 but raises the finding below |
| `UDYAM_VALID` | metric BOOL | section 2.3 |
| `KYC_IDENTITY_MISMATCH` | finding CRITICAL, CONTRADICTION | MISMATCH on PAN, name, GSTIN-PAN or DOI; cites the F ids of both sides |
| `KYC_IDENTITY_POSSIBLE` | finding MEDIUM, INFERRED | POSSIBLE name outcome |
| `UDYAM_INVALID` | finding HIGH, CONTRADICTION | any Udyam check fails |
| `BUREAU_MISSING_THIN_FILE` | finding INFO, MISSING | thin-file card used |
| `BUREAU_STALE` | finding LOW / MEDIUM | report older than `scoring.bureau_stale_days` (MEDIUM if older than twice that) |
| `RISK_INCONCLUSIVE` | finding HIGH, MISSING | no grade (too much weight missing, or a knock-out fact missing) |

## 4. Failure ladder
1. **Retry:** not needed (deterministic; the same input gives the same output).
2. **Fallback:** no bureau report or too little history -> thin-file card (`BUREAU_MISSING_THIN_FILE`).
3. **INCONCLUSIVE:** too much scorecard weight missing, or a knock-out fact (KYC, fraud counts) missing -> grade INCONCLUSIVE +
   `RISK_INCONCLUSIVE`; Policy's hard rule "risk grade available" then blocks (UNKNOWN = fail on hard), CCR-004 item 3.
4. **Fail closed:** scorecard text invalid (`ScorecardInvalid`) or its hash differs from the case's pinned hash -> `status=failed`,
   `AGENT_FAILED`, no assessment written. The worker refuses to start with an invalid scorecard.
5. **Bad identifier text** (non-ASCII, wrong length) is a finding, never an exception.

## 5. Tests
Built (T-KYC, `tests/credit_risk/test_identity.py`): PAN valid for every holder type, lowercase, whitespace, internal space,
truncated, wrong positions, unknown holder type, Cyrillic and fullwidth look-alikes; GSTIN valid, every check character accepted,
state codes 00/39/99 rejected and 97 accepted, entity 0, missing `Z`, embedded PAN invalid or different from the applicant's;
Udyam valid, lowercase, truncated, missing hyphens, letters in digits, `UDYAM-I-`, Arabic-Indic digit; names: matching variants,
POSSIBLE variants with reasons (symmetric), mismatches, same-initials false friends, unusable names.
Planned with the agent (Week 2): T-CR-xx contract validity of `AgentOutput`; `ctx.llm` never touched; thin-file switch end to end;
hash mismatch fails closed; idempotency (run twice, same records).

## 6. Stub (after contracts v1.0, Sun 6 Dec)
`agents/credit_risk/agent.py` with first line `# STUB: replaced in Week 2 by the real agent`, `IS_STUB = True`, returning a
contract-valid `AgentOutput` with `status=ok` and **no** fabricated findings or assessment; test that it validates and never touches
`ctx.llm`. **DONE (2 Dec, contracts 0.2.2)**: `agents/credit_risk/agent.py` (`IS_STUB = True`, `run` returns a
contract-valid `AgentOutput` with `status=ok`, no findings/metrics/assessment, no writes, never reads `ctx`); tests
`tests/credit_risk/test_stub.py` (T-CR-01..06, every port is a fail-on-touch spy). Re-check after the v1.0 freeze.

## 6a. Real agent (W2-RS-02, Week 2; replaces the stub)
Code: `agent.py` (`run`, `make_run`, `make_run_from_text`), `checks.py` (`KYC_MATCH`, `UDYAM_VALID`), with `facts.py` and
`identity.py` unchanged in behaviour. Tests: `tests/credit_risk/test_agent.py` (T-CR-10..28, fake reader, labelled test input),
`test_agent_store.py` (T-CR-40..43, real store, scenarios exactly as generated), `test_checks.py` (T-CRK-01..12).
Decisions taken in the code (each is open to review; none changes a contract):
- **Scorecard wiring.** The scorecard cannot reach the agent through `AgentContext` and agents do no file I/O. `make_run`
  takes a loaded scorecard and the pinned hash (`SCORECARD_V1_HASH`, a test checks the file still hashes to it) and fails
  closed on a mismatch; `make_run_from_text` also fails closed on invalid text. The default `run`, which the registry finds
  today, writes the identity facts and findings but **no** `RiskAssessment`, and reports `SCORECARD_NOT_WIRED`.
  **Answered by Nikhil (Sun 6 Dec 2026):** he adds `load_scorecard()` at worker start (hash must equal
  `SCORECARD_V1_HASH`), due Wed 9 Dec; Rishith then registers `make_run_from_text` with it (one line, in his PR). Until
  then the tests load the scorecard text themselves.
- **Fraud finished?** **Decided by Nikhil (Sun 6 Dec 2026):** a RANGE `BANK_TO_GST_RATIO` metric exists for the run, in
  any status (test T-CR-29). No metric: fraud counts are missing and the grade is INCONCLUSIVE. A failed Fraud agent is
  shown by the Challenger's `CHK_AGENT_FAILED` objection.
- **Evidence first.** A scored fact with no evidence id is dropped (`NO_EVIDENCE:<fact>`); an identity comparison whose
  two sides do not both cite field evidence is not used. `KYC_MATCH = 1` is never claimed without cited evidence.
- **`KYC_MATCH` scope.** Required: name and PAN, KYC pack against the application. Optional: the applicant's COMMERCIAL
  bureau report and the PAN inside the application's GSTIN. The Udyam record is checked only in `UDYAM_VALID`, so one fact
  never raises two findings. A GSTIN failing for another reason (e.g. state code `00`) is listed, not decisive.
- **PLANNED, not built:** the date-of-incorporation comparison (section 2.5). The fixtures cite no date evidence yet.
- **`BUREAU_MISSING_THIN_FILE`:** `history_months` is 0 when no history is usable; `no_txn_reason` says which case.
- **`BUREAU_STALE`:** limit 90 days (`config/app.yaml`, passed in by the caller once config is wired); LOW over the limit,
  MEDIUM over twice the limit.
What the scenarios give today (T-CR-40, real store, no test input): A and C are INCONCLUSIVE (no Cash-Flow or Fraud
output; bureau report of UNKNOWN kind; application fields without evidence) and raise `UDYAM_INVALID` (`FORMAT`: the
generator writes `UDYAM-SYN-0001`). B has no identity documents. The generator fixes are Sathwik's W2-SW-12 (due Fri 11
Dec, Nikhil's answer); until then the tests build their own inputs. With labelled test input (T-CR-12..14) A grades A, C
gives exactly A's facts, and an injected CRITICAL or HIGH fraud finding caps at E or D and is cited in the cap.
  - *Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*

## 8. Fact-building table (written Wed 2 Dec 2026 against contracts 0.2.2; updated Thu 3 Dec 2026 for 0.2.3 and A6-A9)
Every scorecard fact (`kernel/scoring/schema.py` `KNOWN_FACTS`) and the identity inputs, with the exact contract field it is built
from. Sources read: `contracts/parsed.py` (PROVISIONAL bureau/KYC/Udyam/application fields, decision B8), `contracts/metrics.py`,
`contracts/codes.py` `METRIC_CODES`, `contracts/findings.py`, `contracts/ports.py` `CaseReader`. **No field is guessed: a fact without
a source today is marked NO SOURCE and is listed in CCR-004 section 12 (addendum for Nikhil).** Hansika's parser decisions (Thu noon)
may rename PROVISIONAL fields; any change there is handled as a change request.
**Update Thu 3 Dec 2026** (`docs/contracts/decisions/CCR-001-decisions.md` sections C, E, F): A1-A5 ACCEPTED (A2 with the rename
`dpd30_12m_count` / `dpd90_24m_count`); they land in **contracts 0.2.3** (Nikhil's commit, expected Fri 4 Dec). Rows depending on them
say "PENDING contracts 0.2.3": the new fields are **not** used in code before 0.2.3 is on `integration`. A6-A9 are PENDING Nikhil's
supplement (Fri 4 Dec 12:00); the proposals in CCR-004 section 12 stand unchanged.
**Update Thu 3 Dec 2026, later (contracts 0.2.3 merged; `docs/contracts/decisions/CCR-003-004-supplement.md` A6-A9, item 34):**
A1-A5 are in the contract types and A6-A9 are decided; the rows below say what is decided. The rules are implemented in
`src/saakshya/agents/credit_risk/facts.py` (`build_fact_table`, pure; tests `tests/credit_risk/test_facts.py` T-CRF-01..14,
including a shuffle-determinism test). The agent itself stays a STUB until Week 2: nothing calls the fact table outside tests yet.
- **One candidate or MISSING (A6, A9):** a metric fact reads exactly one `Metric` with the same code, written by its producer
  agent, for this run, with the expected `Period` kind (RANGE; FY for `DSCR`); MONTH/QUARTER metrics are ignored. Zero or several
  candidates, an INCONCLUSIVE value, or a unit other than `KNOWN_FACTS` gives MISSING, never first-wins, named in
  `AgentOutput.missing` as `MISSING_METRIC:`, `AMBIGUOUS_METRIC:`, `INCONCLUSIVE_METRIC:` or `UNIT_MISMATCH:<code>`.
- **UNKNOWN is never the applicant's:** only a `BureauReport` with `report_kind == "COMMERCIAL"` and only a `KycPack` with
  `subject == "APPLICANT"` are used, exactly one each, else MISSING (`MISSING_SOURCE:` / `AMBIGUOUS_SOURCE:` `BUREAU_REPORT`,
  `KYC_APPLICANT`). CONSUMER and UNKNOWN reports and UNKNOWN packs are ignored, never guessed.
- **Not enforced in code (ASSUMPTION):** that the single RANGE `BANK_TO_GST_RATIO` spans the whole statement window. The producer
  (Sathwik) writes exactly one RANGE ratio per run; the selector does not compare its dates with the statements.

| # | Scorecard fact | Unit | Built from (contract field) | Evidence ids cited | Missing when | Status |
|---|---|---|---|---|---|---|
| 1 | `BUREAU_SCORE` | integer | `BureauReport.bureau_score` (`None` = "no history") | `BureauReport.field_ev_ids["bureau_score"]` (key convention: addendum A3) | no `BureauReport`, or `bureau_score is None` | OK (PROVISIONAL field) |
| 2 | `BUREAU_HISTORY_MONTHS` | months | `BureauReport.history_months: int \| None` (`None` = not printed, never guessed) | `field_ev_ids["history_months"]` | no report, or field `None` | OK; field in contracts 0.2.3 (A1) |
| 3 | `BUREAU_DPD30_12M` | count | `BureauReport.dpd30_12m_count` (accounts 30+ days past due, last 12 months) | `field_ev_ids["dpd30_12m_count"]` | field `None` | OK; renamed from `dpd_12m_count` in contracts 0.2.3 (A2, CCR-001 J3) |
| 4 | `BUREAU_DPD90_24M` | count | `BureauReport.dpd90_24m_count` (accounts 90+ days past due, last 24 months) | `field_ev_ids["dpd90_24m_count"]` | field `None` | OK; renamed from `dpd_24m_count` in contracts 0.2.3 (A2) |
| 5 | `BUREAU_UTILISATION_BP` | bp | `BureauReport.utilisation_bp` (0..10000) | `field_ev_ids["utilisation_bp"]` | field `None` | OK (PROVISIONAL) |
| 6 | `BUREAU_ENQUIRIES_6M` | count | `BureauReport.enquiries_6m_count` | `field_ev_ids["enquiries_6m_count"]` | field `None` | OK (PROVISIONAL) |
| 7 | `VINTAGE_MONTHS` | months | `LoanApplication.date_of_commencement` and `ctx.clock.now()` (whole calendar months, pure helper `kernel/scoring/vintage.py`; never the wall clock) | `LoanApplication.field_ev_ids["date_of_commencement"]` | no application or more than one, field `None`, or a date after today | **DECIDED (A8 ACCEPTED, supplement, Thu 3 Dec 2026)** |
| 8 | `ABB` | paise | the one `Metric` code `ABB`, unit `PAISE`, RANGE period, written by `CASH_FLOW` for this run | `Metric.input_ev_ids` | zero or several candidates, or `status == INCONCLUSIVE` | **DECIDED (A9 ACCEPTED)** |
| 9 | `BOUNCE_COUNT` | count | the one `Metric` code `BOUNCE_COUNT`, unit `COUNT`, RANGE period (`CASH_FLOW`) | `Metric.input_ev_ids` | as above | **DECIDED (A9)** |
| 10 | `CASH_DEPOSIT_SHARE` | bp | the one `Metric` code `CASH_DEPOSIT_SHARE`, unit `BPS`, RANGE period (`CASH_FLOW`) | `Metric.input_ev_ids` | as above | **DECIDED (A9)** |
| 11 | `MONTHS_COVERED` | months | the one `Metric` code `MONTHS_COVERED`, unit `MONTHS`, RANGE period (`CASH_FLOW`) | `Metric.input_ev_ids` | as above | **DECIDED (A9)** |
| 12 | `DSCR` | ratio (4 dp) | the one `Metric` code `DSCR`, unit `RATIO`, **FY** period (`CASH_FLOW`); **never** `DSCR_BANK_PROXY`; not `DSCR_PROFORMA` (written by Structuring, which runs after Credit Risk) | `Metric.input_ev_ids` | as above (debt-free applicants: INCONCLUSIVE -> missing, 5 points, R4 P13) | **DECIDED (A9)** |
| 13 | `BANK_TO_GST_RATIO` | ratio (4 dp) | the one `Metric` code `BANK_TO_GST_RATIO`, unit `RATIO`, RANGE period over the statement window, written by `FRAUD`; MONTH/QUARTER ratios are ignored | `Metric.input_ev_ids` | zero or several RANGE candidates (`AMBIGUOUS_METRIC:BANK_TO_GST_RATIO`, never first-wins), or INCONCLUSIVE | **DECIDED (A6 ACCEPTED, supplement, Thu 3 Dec 2026)** |
| 14 | `FRAUD_CRITICAL_COUNT` | count | `CaseReader.findings()` with `agent == FRAUD`, `severity == CRITICAL`, `status == OPEN`, this run; Intake scan findings (`HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE`) are **not** counted | the counted findings' ids (for `RiskCap.finding_ids`) | never missing once the Fraud agent completed; missing if it did not (then INCONCLUSIVE through the knock-out) | **DECIDED (A7 ACCEPTED, supplement, Thu 3 Dec 2026)** |
| 15 | `FRAUD_HIGH_COUNT` | count | same, `severity == HIGH` | same | same | **DECIDED (A7)** |
| 16 | `KYC_MATCH` | 0/1 | this agent's identity checks (rows 17-20) | the compared fields' ev ids | a required name/PAN missing -> INCONCLUSIVE | OK |
| 17 | identity: applicant name | text | `LoanApplication.applicant_name`, `KycPack.name`, `UdyamRecord.name`, `BureauReport.name` | each `field_ev_ids["name"]` / `["applicant_name"]` | any `None` -> that comparison skipped, listed | OK (PROVISIONAL); the applicant's pack is the one with `KycPack.subject == "APPLICANT"` (A4, in contracts 0.2.3); `UNKNOWN` is never the applicant's; none or several -> `KYC_MATCH` missing |
| 18 | identity: PAN | text | `LoanApplication.pan`, `KycPack.pan`, `UdyamRecord.pan`, `BureauReport.pan` | `field_ev_ids["pan"]` | as above | OK (PROVISIONAL) |
| 19 | identity: GSTIN-embedded PAN | text | `LoanApplication.gstin` (structure check, no checksum) | `field_ev_ids["gstin"]` | field `None` | OK (PROVISIONAL) |
| 20 | identity: dates | date | `KycPack.date_of_birth_or_incorporation`, `UdyamRecord.date_of_incorporation`, `LoanApplication.date_of_commencement` | `field_ev_ids[...]` | any `None` | **DECIDED (A8 ACCEPTED):** a difference between `date_of_commencement` and `date_of_incorporation` is **not** an identity failure by itself (a firm can incorporate before or after it starts trading) |
| 21 | `UDYAM_VALID` inputs | - | `UdyamRecord.registration_number`, `.name`, `.pan`, `.enterprise_class` | `UdyamRecord.field_ev_ids[...]` | no `UdyamRecord` -> `UDYAM_VALID` INCONCLUSIVE | OK (PROVISIONAL) |
| 22 | thin-file switch | - | no `BureauReport` of `report_kind == "COMMERCIAL"` for the applicant, or `bureau_score is None`, or `history_months` < 6 | - | - | OK; fields in contracts 0.2.3 (A1 + A5); `CONSUMER` and `UNKNOWN` reports never count as the applicant's |
| 23 | `BUREAU_STALE` | days | `BureauReport.report_date` and `ctx.clock.now()`, limit `scoring.bureau_stale_days` (`config/app.yaml`, 90) | `field_ev_ids["report_date"]` | field `None` | OK (PROVISIONAL) |
| 24 | evidence keys for rows 1-7, 17-23 | - | `field_ev_ids` keys equal the model's field names, validated on `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication` | - | - | OK; validated by the contract types from 0.2.3 (A3) |

**Consequence today (Thu 3 Dec, after 0.2.3):** the fact table is built and tested against the 0.2.3 field names
(`history_months`, `dpd30_12m_count`, `dpd90_24m_count`, `report_kind`, `KycPack.subject`, field-name `field_ev_ids` keys). The stub
(section 6) still produces no assessment; the real agent (Week 2) wires `build_fact_table`, the identity checks (`KYC_MATCH`) and
`kernel.scoring.score` together.

## 7. Open questions
1. Nikhil: should a POSSIBLE name outcome set `KYC_MATCH` to 1 (current proposal, the officer resolves the objection) or leave it
   INCONCLUSIVE?
2. Hansika: are bureau names and PANs extracted as F-kind evidence fields (needed to cite both sides of a mismatch)?
3. Saket: confirm the Challenger maps `KYC_IDENTITY_MISMATCH` to a HARD objection (CCR-004 item 3).
