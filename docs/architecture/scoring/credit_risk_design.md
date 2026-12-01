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
`ctx.llm`. **BLOCKED** until `AgentOutput` exists in contracts (v0.1 not published on 1 Dec).

## 7. Open questions
1. Nikhil: should a POSSIBLE name outcome set `KYC_MATCH` to 1 (current proposal, the officer resolves the objection) or leave it
   INCONCLUSIVE?
2. Hansika: are bureau names and PANs extracted as F-kind evidence fields (needed to cite both sides of a mismatch)?
3. Saket: confirm the Challenger maps `KYC_IDENTITY_MISMATCH` to a HARD objection (CCR-004 item 3).
