# CCR-004: API, UI and Credit-Risk scoring needs from contracts v0.1/v1.0
Requested by: Rishith   Date: Tue 1 Dec 2026   Needed by: input to v0.1 (Wed 2 Dec 18:00); must be settled by the v1.0 freeze (Sun 6 Dec)

Status: **FINAL from the requester's side (Tue 1 Dec 2026)**; decided by Nikhil, see docs/contracts/decisions/CCR-003-004-decisions.md and CCR-003-004-supplement.md; all accepted items are in contracts 1.0.0 (decision table at the end).
Item numbers are stable so they can be referred to as `CCR-004/n`.
Written before contracts v0.1 exists (`src/saakshya/contracts/` was still empty on every branch at the last fetch, 1 Dec),
so every item is checked against `docs/architecture/saakshya_architecture.md` v0.3 (sections 5.5, 5.6, 5.8, 8, 9, 10)
and cross-checked against Sathwik's CCR-003 (section 11). The v0.1 gap list (section 10) was added on Wed 2 Dec 2026 after
contracts v0.1 was merged into `integration`.

Conventions used in every proposal below (from the architecture):
pydantic only; `model_config = ConfigDict(frozen=True, extra="forbid")`; no `float`, no `Any`; money = `int` paise;
ratios = `Decimal` serialised as string; every top-level model has `schema_version`; routing reads enums and codes, never prose.
Type names in this document are proposals; Nikhil may rename them. Test ids `T-CCR4-xx` are contract tests I propose
for `tests/contracts/` (Nikhil's folder; he decides whether to adopt them) plus my own tests in `tests/{api,scoring,credit_risk}/`.

---------------------------------------------------------------------

## What I need changed in contracts (summary)
| # | Item | Kind | Priority |
|---|---|---|---|
| 1 | `RiskAssessment` + `RiskFactorResult` + `RiskGrade`, and a slot for it in `AgentOutput` | new types + field | MUST (v1.0) |
| 2 | Metric unit `BOOL` for `KYC_MATCH`, `UDYAM_VALID` | enum value + validator | MUST (v1.0) |
| 3 | Credit-Risk finding codes in the finding-code registry | registry entries | MUST (v1.0) |
| 4 | Review-packet read-model fields on `Objection`, `CamSentence`, `CamVersion`, `LoanProposal`, `PolicyResult`, `CaseState`, `Decision` | fields | MUST (v1.0) |
| 5 | Error catalogue entry shape + `E-AUTH-*`, `E-API-*`, `E-SYS-*` codes | catalogue | MUST (v0.1 if possible: the API skeleton uses it on Thu 3 Dec) |
| 6 | `AuditAction` enum values + typed audit fields | enum + fields | MUST (v1.0) |
| 7 | Config keys in `config/app.yaml` (not a contract; listed here so it is reviewed once) | config | SHOULD (Thu 3 Dec) |
| 8 | Interface needs from Nikhil, Sathwik, Hansika, Saket | information | MUST before Week 2 |
| 9 | `UntrustedText` marker type for document-derived text | new type alias | SHOULD (v1.0) |
| 11 | Alignment with CCR-003 (Sathwik): metric value type, evidence rule exception for identity findings, `params` | alignment | MUST (v1.0) |

---------------------------------------------------------------------

## 1. `RiskAssessment` (new): the Credit-Risk agent's grade
### What
```python
class RiskGrade(StrEnum):  # ordered best -> worst; INCONCLUSIVE is NOT a grade
    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"
    INCONCLUSIVE = "INCONCLUSIVE"


class RiskFactorStatus(StrEnum):
    OK = "OK"
    MISSING = "MISSING"


class RiskFactorResult(BaseModel):
    factor_code: str  # pattern ^[A-Z][A-Z0-9_]{1,39}$, unique within one assessment
    fact_code: str  # the metric / bureau field it read, same pattern
    observed_text: str | None  # human display of the observed value, max 64 chars; None iff MISSING
    band_label: str | None  # e.g. "DPD_30_PLUS_0"; None iff MISSING; max 40 chars
    points: int  # 0 <= points <= max_points; 0 when MISSING
    max_points: int  # > 0
    status: RiskFactorStatus
    ev_ids: tuple[EvidenceRef, ...]  # non-empty iff OK; empty iff MISSING


class RiskCap(BaseModel):  # a knock-out that capped the grade
    cap_code: (
        str  # e.g. "CAP_CRITICAL_FRAUD", "CAP_KYC_MISMATCH", "CAP_HIGH_FRAUD", "CAP_THIN_FILE"
    )
    capped_at: RiskGrade  # A..E only
    finding_ids: tuple[str, ...]  # the findings that triggered it (may be empty for CAP_THIN_FILE)


class RiskAssessment(BaseModel):
    schema_version: str
    case_id: str
    run_no: int  # >= 1
    agent: AgentName  # must equal AgentName.CREDIT_RISK
    grade: RiskGrade
    score_points: int  # 0 <= score_points <= max_points
    max_points: (
        int  # == 100 for both scorecards (validated in kernel/scoring; contract only checks > 0)
    )
    scored_weight_pct: int  # 0..100: share of max_points whose facts were present
    thin_file: bool
    scorecard_id: (
        str  # "standard" | "thin_file" style id, pattern as factor_code but lowercase allowed
    )
    scorecard_version: str  # semver
    scorecard_hash: str  # sha256 hex, 64 lowercase chars
    factors: tuple[RiskFactorResult, ...]  # non-empty, factor_code unique
    caps_applied: tuple[RiskCap, ...]
    basis: FactBasis  # always CALCULATED
```
Model validators (each one is a test):
- `grade == INCONCLUSIVE` iff `scored_weight_pct < scoring.min_scored_weight_pct` - **cannot be checked in the contract** (config value), so the contract only checks: if `grade == INCONCLUSIVE` then `caps_applied` is empty. The threshold check lives in `kernel/scoring` (T-SCR).
- `score_points == sum(f.points for f in factors)` and `max_points == sum(f.max_points for f in factors)`.
- `status == MISSING` implies `points == 0`, `ev_ids == ()`, `observed_text is None`.
- `thin_file == True` implies `grade != A` (best reachable grade on the thin-file path is B).
- every `RiskCap.capped_at` is not INCONCLUSIVE, and `grade` is not better than the worst `capped_at`.
- `basis == CALCULATED` (section 5.4: a CALCULATED record needs a formula id and input evidence; here the formula id is the pair `scorecard_id`+`scorecard_version`, pinned by `scorecard_hash`, and the inputs are the factors' `ev_ids`). **Question for Nikhil:** does the 5.4 contract test accept that, or should `RiskAssessment` also carry `formula_id = "scoring.scorecard"` + `formula_version`?

Plus two contract-level additions so the record can flow:
- `AgentOutput.risk_assessment: RiskAssessment | None = None` - section 5.8's `AgentOutput` lists findings/metrics/objections/messages but has no slot for a structured, non-metric result. Validator: non-None only when `agent == CREDIT_RISK`.
- `CaseReader.get_risk_assessment(case_id: str, run_no: int) -> RiskAssessment | None` on the port, for Policy, Structuring, CAM claim builder and the API review packet.

### Why a dedicated type and NOT a `CATEGORY` metric unit
`Metric.value` is a Decimal-string (5.5/5.6). A grade is ordinal-categorical; putting `"B"` in a Decimal field breaks the type, and a
`CATEGORY` unit would make `Metric.value` a union type that every Metric reader (Policy, CAM, UI) must branch on. The grade also needs
data a Metric cannot carry: the per-factor breakdown (FR-5 explainability, shown in the UI and cited by the CAM), the knock-out caps,
the thin-file flag, and the scorecard hash pinned per case (D14). One typed record avoids a grade metric and a factor list drifting apart.
I do NOT also emit a grade Metric (two sources of truth). If Policy rules need a number, `RiskGrade` order is defined in the contract
(helper `risk_grade_rank(g) -> int`, A=1..E=5, INCONCLUSIVE raises) so Saket compares ranks, not strings.

### Tests
T-CCR4-01 round-trip JSON of a full `RiskAssessment`; T-CCR4-02 each validator above rejects a violating instance;
T-CCR4-03 `AgentOutput` with `risk_assessment` from a non-credit-risk agent is rejected; T-CCR4-04 `risk_grade_rank` order and
INCONCLUSIVE raises; T-CCR4-05 JSON schema snapshot (contracts semver rule, section 8).

---------------------------------------------------------------------

## 2. Metric unit `BOOL` for `KYC_MATCH` and `UDYAM_VALID`
### What
Add `MetricUnit.BOOL`. Validator on `Metric`: if `unit == BOOL` then `value` is the **int** `0` or `1` (aligned with CCR-003/5,
which proposes `Metric.value: int | DecimalStr | None`; `bool` itself is rejected so `True` cannot slip in as `1`).
Status follows the normal rules: if the agent could not check (no KYC pack, no Udyam record) the metric is written with
`status = INCONCLUSIVE`, `value = None` and an `inconclusive_reason` (CCR-003/5, e.g. `MISSING_INPUT`); no value is guessed
(FC-4); Policy's UNKNOWN=fail-on-hard rule then applies.
Writer: **the Credit-Risk agent** (agent 4: "bureau/KYC identity checks", section 7). Readers: Policy (hard rules), CAM claim builder, UI.

### Why not `COUNT` 0/1
A count of 1 and "true" are different facts; with COUNT a later reader could sum or compare `>= 1` and nothing would catch `2`.
`BOOL` makes the meaning explicit and the validator rejects anything but 0/1.

### Question for Nikhil
`KYC_MATCH`/`UDYAM_VALID` are rule outputs, not formulas from `kernel/finance`. Proposed: basis `CALCULATED`, `formula_id`
`"credit_risk.kyc_match"` / `"credit_risk.udyam_valid"`, version `"1"`, input ev_ids = the field evidence compared (F kind).
Is a non-`kernel/finance` formula-id namespace acceptable, or should these be `INFERRED`? (I prefer CALCULATED: they are deterministic.)

### Tests
T-CCR4-06 BOOL metric with value `2`, `-1`, `"1"`, `"0.0"`, `True` rejected; `0`/`1` accepted; T-CCR4-07 INCONCLUSIVE BOOL
metric with a value, or without `inconclusive_reason`, is rejected.

---------------------------------------------------------------------

## 3. Finding codes raised by the Credit-Risk agent
Add to the finding-code registry for `AgentName.CREDIT_RISK` (section 5.7: the write facade only accepts codes in the agent's registry):

| Code | Basis (5.4) | Severity | Evidence required | Required `params` (CCR-003/6 shape) | Meaning | Proposed objection class (Saket's Challenger maps it) |
|---|---|---|---|---|---|---|
| `KYC_IDENTITY_MISMATCH` | CONTRADICTION | CRITICAL | >= 2 F-kind ev_ids from >= 2 different documents (both names/PANs) | `field` str (`PAN`/`NAME`/`GSTIN_PAN`/`DOI`), `doc_pair` str (e.g. `APPLICATION>KYC`) | rule KYC-01: PAN or name differs between application / KYC / Udyam / bureau | HARD (identity failure cannot be answered away) **[for Nikhil: D8 lists HARD causes; propose adding this]** |
| `KYC_IDENTITY_POSSIBLE` | INFERRED | MEDIUM | >= 2 F-kind ev_ids, >= 2 documents | `field` str, `doc_pair` str, `match_level` str = `POSSIBLE` | small name differences (initials, suffix, spelling) | OVERRIDABLE |
| `UDYAM_INVALID` | CONTRADICTION | HIGH | >= 1 F-kind ev_id | `failed_check` str (`FORMAT`/`NAME`/`PAN`/`CLASS`) | Udyam number format / name / PAN check failed | OVERRIDABLE |
| `BUREAU_MISSING_THIN_FILE` | MISSING | INFO | none: `no_txn_reason="MISSING_DOCUMENT"` (or `INSUFFICIENT_HISTORY`) | `history_months` int (0 if no report) | no bureau report or too little history; thin-file scorecard used | none (stated in CAM) |
| `BUREAU_STALE` | CONTRADICTION | LOW if age <= 2x limit, else MEDIUM | >= 1 F-kind ev_id (report date) | `report_age_days` int, `limit_days` int | report older than `scoring.bureau_stale_days` | OVERRIDABLE |
| `RISK_INCONCLUSIVE` | MISSING | HIGH | none: `no_txn_reason="INSUFFICIENT_DATA"` | `scored_weight_pct` int, `min_scored_weight_pct` int | too much scorecard weight missing; no grade issued | handled by Policy, see below |

None of these codes uses basis `RISK_INDICATOR`, so CCR-003/8's rule ("a RISK_INDICATOR finding must cite at least one kind-T id")
does not apply to them; see section 11 for the exact validator wording that keeps both CCRs compatible.

Needed in the contract:
- `Finding` must allow F-kind (field) evidence, not only T-kind transaction ids (the fraud findings use T; identity findings cite fields).
- A validator hook or registry metadata `min_ev_ids` / `min_distinct_docs` per code so `KYC_IDENTITY_MISMATCH` without evidence of both sides is rejected at write (EV-1). If Nikhil prefers to keep this out of contracts, I enforce it in `agents/credit_risk` tests only.
- Machine-readable detail goes in `Finding.params` (CCR-003/6: `Mapping[str, int | str | bool]`, required keys per code, as in the table), so routing never reads prose. (The earlier draft asked for a separate `Finding.code_detail`; **withdrawn** in favour of CCR-003/6, one mechanism for everyone.)
- `no_txn_reason` values I need in addition to CCR-003's: `INSUFFICIENT_HISTORY`, `INSUFFICIENT_DATA`.
- **`RISK_INCONCLUSIVE` blocking**: proposal for Saket - a Policy hard rule "risk grade available" whose UNKNOWN result fails (existing UNKNOWN=fail-on-hard rule), so an ungraded case is blocked by policy, not by a new objection type. Structuring cannot price without a grade anyway.
- Confirm the `Severity` enum is exactly `INFO, LOW, MEDIUM, HIGH, CRITICAL`.

Tests: T-CCR4-08 credit-risk writer rejects a code outside its registry; T-CCR4-09 `KYC_IDENTITY_MISMATCH` with one document's evidence is rejected (if adopted in contracts) - and T-KYC tests in `tests/credit_risk/` either way.

---------------------------------------------------------------------

## 4. API read-model support (the review packet)
`GET /api/v1/cases/{case_id}/review` returns one packet; the UI must show the officer exactly what they approve (HA-1, D7, D8).
For each embedded type, what the UI needs. **[NEED]** = not listed for that type in the architecture today; please add or confirm.

| Type | Fields the API/UI needs | Why |
|---|---|---|
| `CaseState` | `case_id`, `status: CaseStatus`, `case_version: int` (increments on every state change), `current_run_no: int \| None`, `created_at`, `updated_at` (UTC, timezone-aware) **[NEED: confirm case_version lives here]**, `synthetic: bool` **[NEED]** | stale-approval check (E-DEC-001); status chips; synthetic banner |
| `CaseStatus` | the full ordered enum and which states allow which actions **[NEED: published list]** | UI status chips and disabled buttons; no free text |
| `LoanProposal` | `proposal_id`, `proposal_hash` (sha256 hex), `amount_paise: int`, `tenure_months: int`, `emi_paise: int`, `rate_bp: int` (basis points), `binding_constraint: str` (code), `scenarios: tuple[ProposalScenario, ...]` **[NEED: scenario type]**, `risk_grade: RiskGrade` (the grade used for pricing) **[NEED]** | decision binding; show what is being sanctioned |
| `CamVersion` | `cam_version_no: int`, `cam_hash`, `run_no`, `sentences: tuple[CamSentence, ...]`, `limitations: tuple[str, ...]` (e.g. thin-file, structure-only GSTIN check) **[NEED]** | binding + provenance |
| `CamSentence` | `sentence_id`, `section` (enum), `text` (verified text), `claim_ids: tuple[str, ...]`, `ev_ids: tuple[EvidenceRef, ...]`, `status: OK \| DELETED_INSUFFICIENT_EVIDENCE` **[NEED: status]** | evidence chips per sentence; show deleted claims honestly |
| `Objection` | `objection_id`, `severity`, `blocker_class: HARD \| OVERRIDABLE`, `status: OPEN \| ANSWERED \| CLEARED \| WITHDRAWN` **[NEED: status enum]**, `owner_agent`, `code`, `text` (UntrustedText if LLM-authored), `ev_ids`, `round: int`, `answer_text: str \| None`, `answered_by: str \| None` (user id), `answered_at: datetime \| None` **[NEED: the three answer fields]** | D8: show which objections block and the officer's written answers; validator: ANSWERED implies all three set and `blocker_class == OVERRIDABLE` |
| `PolicyResult` | `rule_id`, `rule_kind: HARD \| SOFT`, `outcome: PASS \| FAIL \| UNKNOWN`, `observed_text`, `threshold_text`, `ev_ids`, `policy_hash` | show policy status per rule |
| `Metric` / `Finding` | as in 5.5; findings keep transaction ev_ids (UC1 rule) | evidence chips; "fraud flags traceable to transaction IDs" |
| `Decision` | see below | decision history on the case page |

Decision split (so the officer identity can never come from the request body):
```python
class DecisionKind(StrEnum):
    APPROVE = "APPROVE"  # UI label: "Approve for sanction"; the ledger entry is a DRAFT "sanction (draft)"
    REJECT = "REJECT"
    SEND_BACK = "SEND_BACK"


class DecisionRequest(BaseModel):  # what the API passes to submit_decision; NO officer field
    case_id: str
    kind: DecisionKind
    case_version: int
    run_no: int
    proposal_hash: str
    cam_hash: str
    reason_text: (
        str  # 1..2000 chars; required for REJECT/SEND_BACK, optional but encouraged for APPROVE
    )
    idempotency_key: str  # 16..64 chars, [A-Za-z0-9-]


class Decision(BaseModel):  # stored record
    decision_id: str
    case_id: str
    kind: DecisionKind
    case_version: int
    run_no: int
    proposal_hash: str
    cam_hash: str
    reason_text: str
    idempotency_key: str
    decided_by: str  # user id, set by the lifecycle function from the authenticated user
    decided_by_role: Role
    decided_at: datetime
```
`submit_decision(request: DecisionRequest, actor: AuthenticatedUser) -> Decision` (signature for Nikhil to confirm).
**No type, enum value, field or code anywhere uses "disburse", "payout" or "release" (S-6).** I will scan the OpenAPI document for this.

Auth types (D10) needed by the API and readable by the store:
```python
class Role(StrEnum):
    OFFICER = "officer"
    ANALYST = "analyst"
    ADMIN = "admin"


class UserPublic(BaseModel):  # never carries the password hash
    user_id: str
    username: str
    role: Role
    disabled: bool


class AuthenticatedUser(BaseModel):  # what the API passes to lifecycle functions
    user_id: str
    role: Role
```
The bcrypt hash stays inside `store` (it is not a contract type). Question: does Nikhil want `AuthenticatedUser` in contracts, or the
lifecycle functions to take `user_id: str` and re-read the role inside the DB transaction (HA-3)? I prefer the latter for safety
(the store re-checks role and `disabled` inside the transaction; the API check is a convenience only).

Tests: T-CCR4-10 `Objection` ANSWERED with a HARD class rejected; ANSWERED without `answered_by` rejected;
T-CCR4-11 `DecisionRequest` has no officer/user field (schema snapshot); T-CCR4-12 no field, enum value or code in the contracts
JSON schema matches `/disburs|payout|release_funds/i` (plain "release" is too broad: it would hit version wording); T-API-xx in my tests: review packet JSON validates against the contract types.

---------------------------------------------------------------------

## 5. Error catalogue
### Entry shape (please confirm or add)
```python
class ErrorSpec(BaseModel):
    code: str  # pattern ^E-[A-Z]{2,4}-\d{3}$
    http_status: int  # 400..599
    retryable: bool
    message_key: str  # short stable key for the UI message table, e.g. "auth.bad_credentials"
```
plus `ERROR_CATALOGUE: Mapping[str, ErrorSpec]` and a test that every code is unique and every `message_key` is unique.

### Codes the API needs (proposed numbers; Nikhil allocates the final ones)
| Code | HTTP | Retryable | Meaning |
|---|---|---|---|
| `E-AUTH-001` | 401 | no | bad credentials (unknown user, wrong password, disabled account at login: ONE response, no enumeration) |
| `E-AUTH-002` | 401 | no | token expired |
| `E-AUTH-003` | 403 | no | role not allowed for this action |
| `E-AUTH-004` | 401 | no | token missing, malformed, wrong signature or wrong algorithm |
| `E-AUTH-005` | 429 | yes | login temporarily locked after repeated failures (username+IP) |
| `E-AUTH-006` | 403 | no | account disabled (authenticated request with a still-valid token) |
| `E-API-001` | 413 | no | payload too large |
| `E-API-002` | 422 | no | request validation failed |
| `E-API-003` | 409 | no | idempotency key reused with a different body (non-decision endpoints; decisions use `E-DEC-004`) |
| `E-API-004` | 429 | yes | rate limited |
| `E-API-005` | 404 | no | resource not found (or not visible to this user) |
| `E-API-006` | 405 | no | method not allowed |
| `E-API-007` | 428 | no | `Idempotency-Key` header missing on a write |
| `E-API-008` | 409 | no | action not allowed in the case's current state (added 1 Dec while building the API skeleton) |
| `E-DEC-005` | 409 | no | objection cannot be answered: HARD class or not OPEN (added 1 Dec; D8) |
| `E-SYS-001` | 500 | yes | unexpected server error (generic; no detail leaked) |
| `E-SYS-002` | 503 | yes | a dependency (store/worker) is not ready |

Existing codes I rely on (please confirm number, status and retryable): `E-DEC-001` stale approval (409), `E-DEC-002` open critical
objection (409), `E-DEC-003` wrong role (403), `E-DEC-004` idempotency conflict (409).

Tests: T-CCR4-13 catalogue uniqueness; T-API-xx every catalogue code maps to the envelope with its `http_status` and `retryable`.

---------------------------------------------------------------------

## 6. Audit actions
`AuditEvent.action` as an enum (not free text):

| Action | Written when | Required fields |
|---|---|---|
| `AUTH_LOGIN_SUCCEEDED` | login ok | `actor_user_id` |
| `AUTH_LOGIN_FAILED` | bad credentials | `actor_user_id` = None if the user is unknown; `subject_ref` = first 16 hex of sha256(username) (raw unknown usernames are never stored: people type passwords into the username field) |
| `AUTH_LOCKED_OUT` | lockout starts | as above |
| `AUTH_LOGOUT` | logout | `actor_user_id` |
| `CASE_CREATED` | case created | `actor_user_id`, `case_id` |
| `RUN_STARTED` | run started | `actor_user_id`, `case_id`, `run_no` |
| `OBJECTION_ANSWERED` | officer answers an OVERRIDABLE objection | `actor_user_id`, `case_id`, `subject_ref` = objection_id |
| `DECISION_ACCEPTED` | decision stored | `actor_user_id`, `case_id`, `subject_ref` = decision_id |
| `DECISION_REFUSED` | decision rejected by the invariant | `actor_user_id`, `case_id`, `error_code` (E-DEC-00x) |
| `AUDIT_CHAIN_VERIFIED` | admin runs verification | `actor_user_id`, `error_code` None or the break |

Typed fields I need on `AuditEvent` (instead of a free `details: dict`): `actor_user_id: str | None`, `case_id: str | None`,
`run_no: int | None`, `subject_ref: str | None` (max 64), `error_code: str | None` (catalogue code), `request_id: str` (uuid),
`client_ip: str | None`. No names, PAN, amounts or document text in audit fields (S-5).
Question: who writes login audit events - an `audit_auth_event(...)` store function I call, or a lifecycle function? (I never write the table myself.)

Tests: T-CCR4-14 `AuditEvent` with an action outside the enum rejected; T-API-xx failed login writes exactly one `AUTH_LOGIN_FAILED` with no raw username.

---------------------------------------------------------------------

## 7. Config values (not a contract; for Nikhil to add to `config/app.yaml`)
```yaml
api:
  max_json_body_bytes: 1048576      # 1 MB; uploads are Hansika's chunked endpoint with its own limits
  access_token_minutes: 60
  login_max_failures: 5             # per username+IP
  login_lockout_minutes: 15
  page_size_default: 20
  page_size_max: 100
  idempotency_ttl_h: 24             # how long a stored idempotent response is replayed
  bcrypt_cost: 13                   # spike R1 (1 Dec): 374 ms per check on Rishith's laptop; tests use 4
scoring:
  bureau_stale_days: 90             # placeholder, synthetic assumption; reviewed with Saket
# CHANGED 1 Dec: min_scored_weight_pct (70) and thin_file_min_history_months (6) are NOT requested in app.yaml any more.
# They change grades, so they now live inside config/scoring/scorecard_v1.yaml and are covered by the scorecard hash (D14).
```
Environment: `SAAKSHYA_AUTH_SECRET` and `SAAKSHYA_DEMO_DATA` are **already in `.env.example`** (checked 1 Dec); nothing more needed there.
Non-contract request in the same spirit: `.github/CODEOWNERS` lists `/src/saakshya/api/routers/` for me but not
`api/app.py`, `api/auth.py`, `api/deps.py`, `api/schemas.py`, `api/errors.py`, `tests/{api,scoring,credit_risk}/`,
`docs/{setup,demo,weekly/slides}/`, `spikes/rishith/` (and `api/routers/{uploads,evidence}.py` should map to Hansika).

---------------------------------------------------------------------

## 8. Interface needs from others (Nikhil relays)
- **Nikhil**: exact signatures of `create_case`, `register_document`, `start_run(case_id)`, `get_status`, `list_pending_review`,
  `submit_decision(...)`, an `answer_objection(...)` lifecycle function (not in the list today; needed for D8), and `list_audit` /
  `verify_audit_chain`; the `users` repository methods: `get_by_username`, `get_by_id`, `record_login_success`,
  `record_login_failure`, and whether lockout state lives in the store (Stage 3) or API memory (PoC); whether lifecycle functions
  are sync or async; the read path for the review packet (one `get_review_packet` or several repository reads).
- **Sathwik**: mostly **answered by CCR-003/5 and /7** (units, quantisation, writers, `Period` model; see section 11).
  Still open: (a) `MONTHLY_TURNOVER` exists only per MONTH; the scorecard needs one value over the statement range. Will there be a
  RANGE-period average, or should the scorecard read `TOTAL_INFLOW` (RANGE) and `MONTHS_COVERED`? (I will not average metrics
  myself: FC-3, one formula module.) (b) `BANK_TO_GST_RATIO` per "aligned window": which window does the scorecard read when several
  exist (proposal: the one covering the most months, ties to the latest)? (c) CCR-003/18: a debt-free applicant gets `DSCR`
  INCONCLUSIVE; the scorecard will treat that as MISSING (0 points, counts toward missing weight) unless a `DSCR_PROFORMA` code exists.
- **Hansika**: `BureauReport` fields: bureau score (and how "no history" is represented), report date, DPD bucket counts for
  12 and 24 months, utilisation (bp), enquiries in 6 months, account count, name and PAN as printed; `KycPack`: name, PAN,
  date of birth/incorporation; `UdyamRecord`: registration number, name, PAN, enterprise class, date of incorporation;
  `LoanApplication`: applicant name, PAN, GSTIN, date of commencement (for vintage); and the F-kind evidence ids for each field.
- **Saket**: grade-to-rate pricing table keys (A..E; behaviour for INCONCLUSIVE = no pricing); whether Policy reads `RiskAssessment`
  via `CaseReader` or wants a metric; the Challenger mapping of my finding codes to objection classes (table in item 3);
  the Policy hard rule "risk grade available".

---------------------------------------------------------------------

## 9. `UntrustedText` (document-derived text marker)
`UntrustedText = Annotated[str, StringConstraints(max_length=2000), Field(json_schema_extra={"x-untrusted": True})]` used on
every field whose text comes from a document or an LLM (narrations, names, excerpts, LLM-authored objection text).
Why: S-1 (documents are data). The marker appears in the OpenAPI schema, so the generated TypeScript types can flag those fields
and a web test can assert they are rendered as plain text. Test: T-CCR4-15 the JSON schema of every listed field carries `x-untrusted`.

---------------------------------------------------------------------

## Why (requirements and failure modes, summary)
FR-5 (scorecard with explanation), FR-10 (human review, answer objections), FR-11 (audit), FC-1/FC-4 (no float, INCONCLUSIVE
not guesses), EV-1 (every finding has provenance), HA-1/HA-2/HA-3 and D7/D8 (binding, blocking objections, role in the
transaction), D10 (local login and roles), D14 (scorecard pinned by hash), S-1 (documents are data), S-4 (authN/authZ on
decisions), S-5 (no PII in logs/audit details), S-6 (no disbursal path). Failure modes 13, 14, 15 (section 9) need the
decision fields and error codes above to be visible to the officer.

## Proposed type or signature
Inline in sections 1 to 6 and 9 above.

## Who else is affected
- **Nikhil**: all contract types; lifecycle signatures; store users/audit; config keys; CODEOWNERS.
- **Saket**: Policy reads `RiskAssessment`/`KYC_MATCH`/`UDYAM_VALID`; pricing by grade; Challenger maps my finding codes; CAM shows
  the factor breakdown, thin-file and structure-only-check limitations.
- **Sathwik**: metric codes/units my scorecard reads (aligned with his CCR-003; three open questions in item 8); the evidence-rule
  wording in section 11 touches his CCR-003/8 validator.
- **Hansika**: bureau/KYC/Udyam/application fields and F-kind evidence; her routers use the same error envelope and `UntrustedText`.

## 12. Addendum A (Wed 2 Dec 2026): scorecard facts without a contract source (for the v1.0 freeze; needed by Fri 4 Dec 12:00)
Built from the fact-building table in `docs/architecture/scoring/credit_risk_design.md` section 8, against contracts **0.2.2**
(`a449ae8`). Each item names the exact field, type, why, and the test that proves it. The parsed-document fields are Hansika's
(CCR-001); Nikhil relays. Nothing here is guessed: where a field exists but its meaning is unclear, the question is stated.

| # | Ask | Proposed type / text | Why (failure if not fixed) | Test that proves it | Priority |
|---|---|---|---|---|---|
| A1 | **Bureau history length** on `BureauReport` | `history_months: int \| None = Field(default=None, ge=0)` (age of the oldest tradeline in full months; `None` when not printed) **or** `oldest_account_opened: date \| None` (the agent computes months with the clock) | the thin-file switch ("history shorter than 6 months -> thin-file card, best grade B") cannot work: an applicant with one month of history would be graded on the standard card and could reach A | `tests/contracts/test_parsed.py`: field accepted, negative refused; my `tests/credit_risk`: 5 months -> thin-file card | **MUST** |
| A2 | **DPD thresholds** of `BureauReport.dpd_12m_count` / `dpd_24m_count` | either rename to `dpd30_12m_count` (accounts 30+ days past due in the last 12 months) and `dpd90_24m_count` (90+ days in 24 months), or state these meanings in the field docstrings | the scorecard's two highest-weight delinquency factors (25 of 100 points) read different buckets than the parser fills, silently mis-scoring every case | docstring/field-name check in `test_parsed.py`; my band tests already use 30+/90+ | **MUST** |
| A3 | **`field_ev_ids` key convention** for `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication` | keys are exactly the model's field names (e.g. `"bureau_score"`, `"pan"`), validated: every key must be a field of the model | `RiskFactorResult` requires non-empty `ev_ids` for every OK factor and identity findings must cite both sides: without a fixed key the agent cannot find the evidence and must mark facts MISSING | contract validator test: unknown key refused | **MUST** |
| A4 | Which `KycPack` belongs to the **applicant** | `KycPack.subject: Literal["APPLICANT", "PROMOTER", "GUARANTOR", "OTHER"]` (or a holder key matching `BankStatement.account_holder_key`) | with several KYC packs (applicant + promoters) the identity check (rule KYC-01) could compare the application with a promoter's PAN and raise a false CRITICAL mismatch | `test_parsed.py`: field required/validated | SHOULD |
| A5 | **Bureau report kind** | `BureauReport.report_kind: Literal["COMMERCIAL", "CONSUMER"]` and whose report it is | MSME files often carry a commercial report for the firm and consumer reports for promoters; the scorecard must read the applicant's commercial report | as above | SHOULD |
| A6 | **Which `BANK_TO_GST_RATIO`** the scorecard reads | rule: the RANGE-period value covering the whole statement window (one per run), or a separate code `BANK_TO_GST_RATIO_OVERALL` | Fraud writes several periods; picking one by guess makes the grade depend on list order | Sathwik's test: exactly one RANGE value per run | SHOULD |
| A7 | **Scope of the fraud counts** | confirm: `FRAUD_CRITICAL_COUNT`/`FRAUD_HIGH_COUNT` count OPEN findings with `agent == FRAUD` only (Intake's `HIDDEN_TEXT`/`TAMPER_METADATA` excluded: the Challenger handles those) | otherwise a hidden-text finding would cap the risk grade at E, double-punishing a document issue the officer can override | decision only | decision |
| A8 | **Vintage date** | confirm vintage = months since `LoanApplication.date_of_commencement` (not `UdyamRecord.date_of_incorporation`), and that a mismatch between the two is not an identity failure by itself | a firm can be incorporated years after it started trading; using the wrong date changes 10-20 points | decision only | decision |
| A9 | **One value per metric per run** for `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED`, `DSCR` | confirm the Cash-Flow agent writes exactly one RANGE-period (or FY for `DSCR`) metric of each code per run | `CaseReader.metrics()` returns every period; without the rule the agent must guess which one to score | Sathwik's metric tests | SHOULD |

### 12.1 Decisions on addendum A (recorded Thu 3 Dec 2026)
Source: `docs/contracts/decisions/CCR-001-decisions.md` (decided Thu 3 Dec 2026 by Nikhil; sections C, E, F).
| # | Decision | Final shape | Lands in |
|---|---|---|---|
| A1 | **ACCEPTED** | `BureauReport.history_months: int \| None` (`None` = not printed, never guessed); the `oldest_account_opened` alternative is not taken | contracts 0.2.3 (landed Thu 3 Dec 2026, see `CHANGELOG.md` v0.2.3 and section 12.1 for the final shape) |
| A2 | **ACCEPTED, RENAMED** | `dpd30_12m_count` (30+ days past due, last 12 months), `dpd90_24m_count` (90+, last 24 months) | contracts 0.2.3 (landed Thu 3 Dec 2026, see `CHANGELOG.md` v0.2.3 and section 12.1 for the final shape) |
| A3 | **ACCEPTED** | every `field_ev_ids` key must be a field name of the model (validator on `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication`) | contracts 0.2.3 (landed Thu 3 Dec 2026, see `CHANGELOG.md` v0.2.3 and section 12.1 for the final shape) |
| A4 | **ACCEPTED** | `KycPack.subject: Literal["APPLICANT", "PROMOTER", "GUARANTOR", "OTHER"]` | contracts 0.2.3 (landed Thu 3 Dec 2026, see `CHANGELOG.md` v0.2.3 and section 12.1 for the final shape) |
| A5 | **ACCEPTED** | `BureauReport.report_kind: Literal["COMMERCIAL", "CONSUMER"]` | contracts 0.2.3 (landed Thu 3 Dec 2026, see `CHANGELOG.md` v0.2.3 and section 12.1 for the final shape) |
| A6-A9 | **ACCEPTED** (Thu 3 Dec 2026) | decided in `docs/contracts/decisions/CCR-003-004-supplement.md`, which wins where it differs from the proposals above | kernel/agent code, no contract change (supplement section A) |
The new fields are not used in code before contracts 0.2.3 is on `integration` (fact table: "PENDING contracts 0.2.3").

## 11. Alignment with CCR-003 (Sathwik, finance/recon/fraud), checked Tue 1 Dec 2026
Read from `origin/feat/sathwik-finance-fraud` (`docs/contracts/requests/CCR-003-finance-recon.md`). Where both CCRs touch the same
type, this CCR now follows CCR-003 so Nikhil does not have to choose between two proposals.

| Topic | CCR-003 says | CCR-004 now says | Conflict? |
|---|---|---|---|
| `Metric.value` type | `int \| DecimalStr \| None`; `None` only with INCONCLUSIVE + `inconclusive_reason` (/5) | BOOL metrics use int `0`/`1`; INCONCLUSIVE BOOL has `None` + reason (item 2, changed) | none after change |
| Metric units | `PAISE`, `BPS`, `RATIO`, `COUNT`, `MONTHS` (/5) | adds `BOOL` only | additive |
| Ratio quantisation | 4 dp, ROUND_HALF_EVEN (/5) | scorecard bands on ratios compare quantised Decimals; band edges in the YAML use at most 4 dp | none |
| Scorecard inputs | `ABB` PAISE, `CASH_DEPOSIT_SHARE` BPS, `BOUNCE_COUNT` COUNT (6 months), `MONTHS_COVERED` MONTHS, `DSCR` RATIO (FY, financials only), `BANK_TO_GST_RATIO` RATIO (written by **Fraud**, not Cash-Flow) | scorecard reads exactly these; never `DSCR_BANK_PROXY` as `DSCR` | none; 3 open questions in item 8 |
| `Finding.params` | `Mapping[str, int \| str \| bool]`, required keys per code (/6) | used for identity/Udyam detail; `code_detail` withdrawn (item 3) | none after change |
| Severity order | `INFO < LOW < MEDIUM < HIGH < CRITICAL` (/6, to confirm) | same | none |
| Evidence rule | RISK_INDICATOR needs >= 1 T id; document-only codes need >= 1 F id; MISSING needs `no_txn_reason` (/8) | my codes are CONTRADICTION / INFERRED (>= 1 F id) or MISSING (`no_txn_reason`) | **wording needed**, below |
| `Finding.ev_ids` cap 60 (/8) | | identity findings cite 2 to 6 ids | none |
| `KycPack` | adds `RelatedPerson` list (/3.6) | needs name, PAN, DOB/DOI fields + F ids (item 8, Hansika) | additive |
| `Period` model (/7) | | `RiskAssessment` has no period; `BureauReport.report_date` is a `date` | none |

**Proposed validator wording for Nikhil (covers both CCRs):** "A `Finding` with basis `RISK_INDICATOR` must cite at least one kind-T
id, except the document-comparison codes listed in CCR-003/8. A `Finding` with basis `CONTRADICTION` or `INFERRED` must cite at least
one kind-T or kind-F id. A `Finding` with basis `MISSING` must carry `no_txn_reason` and may have no ev_ids."
Test (proposed, `tests/contracts/`): T-CCR4-16 `KYC_IDENTITY_MISMATCH` with only F ids is accepted; the same finding with basis
RISK_INDICATOR and no T id is rejected; `RISK_INCONCLUSIVE` without `no_txn_reason` is rejected.

---------------------------------------------------------------------

## 10. v0.1 gap list
Written Wed 2 Dec 2026 against contracts **v0.1** as merged into `integration` (PR #7, `2bcf6c5`; files read in full:
`enums, codes, errors, metrics, findings, objections, decision, audit, state, cam, proposal, agent_io, ports, parsed, policy,
evidence, ids, messages`). `docs/architecture/DECISIONS_LOG.md` records no decision on CCR-004 yet, so nothing below is "rejected":
v0.1 simply follows the master spec. Legend: **MISSING** (not in v0.1), **PARTIAL** (exists, a field or rule is missing),
**DIFFERENT** (exists with another shape; I adapt unless noted), **OK** (covered).

### 10.1 Gaps per CCR-004 item
| CCR-004 item | v0.1 today | Status | Impact on Rishith's module | Ask for v1.0 |
|---|---|---|---|---|
| 1 `RiskAssessment`, `RiskFactorResult`, `RiskGrade` | no such types | **MISSING** | the Credit-Risk agent has no contract type for its main output | add the types (item 1) |
| 1 `AgentOutput.risk_assessment` | `AgentOutput` has findings/metrics/objections/messages only | **MISSING** | the stub can be built, but the real agent cannot return its grade | add the optional field |
| 1 `CaseReader.get_risk_assessment`, `AgentWriter.write_risk_assessment` | not on the ports | **MISSING** | Policy/Structuring/CAM cannot read the grade; the agent cannot write it | add both methods |
| 2 Metric unit `BOOL` | `MetricUnit = PAISE, RATIO, COUNT, PERCENT_BP, DAYS` | **MISSING** | `KYC_MATCH`/`UDYAM_VALID` cannot be written | add `BOOL` (int 0/1) |
| 2 `KYC_MATCH`, `UDYAM_VALID` in `METRIC_CODES` | not registered (`validate_code` would reject them) | **MISSING** | writer refuses them (fail closed) | register both codes |
| 2 `Metric.value` for INCONCLUSIVE | `value: DecimalAsString` is required; no `inconclusive_reason` | **PARTIAL** | an INCONCLUSIVE BOOL metric must carry a fake value | `value: ... | None` + `inconclusive_reason` (same as CCR-003/5) |
| 3 Credit-Risk finding codes | `FINDING_CODES` has none of `KYC_IDENTITY_MISMATCH`, `KYC_IDENTITY_POSSIBLE`, `UDYAM_INVALID`, `BUREAU_MISSING_THIN_FILE`, `BUREAU_STALE`, `RISK_INCONCLUSIVE` | **MISSING** | every Credit-Risk finding would be rejected at construction | register the 6 codes |
| 3 Evidence rule for identity findings | the T-id rule applies to `agent == FRAUD` only; F-id findings from other agents are allowed | **OK** | identity findings citing F ids validate | none (keep as is) |
| 3 `min_distinct_docs` for `KYC_IDENTITY_MISMATCH` | no per-code evidence metadata | **MISSING** (optional) | enforced in my own tests instead | optional; fine to leave to agent tests |
| 3 `Finding.params` | `dict[str, str | int]` (no `bool`) | **DIFFERENT** | my params are str/int only: no change needed | none |
| 4 case read model (`case_version`, created/updated, `synthetic`, current run) | `CaseState` is the orchestrator's graph state; no type carries the current `case_version` | **MISSING** | the API's case list/detail and the stale-approval check need it; my local `CaseSummary` stays | a `CaseRecord`/`CaseSummary` read model (or a store repository type) |
| 4 `CaseStatus` values | `DRAFT, UPLOADED, QUEUED, RUNNING, INTERRUPTED, NEEDS_DOCS, AGENT_FAILED, AWAITING_APPROVAL, APPROVED, REJECTED, SENT_BACK` | **DIFFERENT** | my local enum (`ANALYSING`, `AWAITING_REVIEW`, `FAILED`) must switch to these; UI labels and OpenAPI change. DONE 3 Dec (`e74affe`): the API imports the contract enums | none: I adapt at v1.0; ask only for an allowed-actions-per-status table |
| 4 `LoanProposal` | has `proposal_hash`, `scenarios`, `rate_bps`, `binding_constraint` (REQUESTED / POLICY_CAP / DSCR_CAPACITY) | **PARTIAL** | no `risk_grade` used for pricing; `ProposalScenario` has no label | add `risk_grade`; optional `label` on scenarios |
| 4 `CamVersion` / `CamSentence` | `cam_hash`, `version_no`, `deleted_count`, sentences with `claim_ids`, `ev_ids`, `rendered_text` | **PARTIAL** | no section heading, no per-sentence status, no `limitations` (thin-file, structure-only GSTIN check) | add `section`, `limitations` (sentence status optional: `deleted_count` covers the count) |
| 4 `Objection` | `answer_text`, `answered_by`, `answered_at` present; HARD can never be `CLEARED` | **PARTIAL** | no human-readable `text`/summary field (the UI must show what the objection says); no validator that `CLEARED` needs the three answer fields; statuses are OPEN/CLEARED/SUPERSEDED (an answered OVERRIDABLE objection = `CLEARED`) | add `summary`; add the CLEARED -> answer-fields validator |
| 4 `PolicyResult` | `outcome`, `kind`, `input_ev_ids`, `value_shown` | **PARTIAL** | no threshold text for the UI | optional `threshold_shown` |
| 4 `Decision` | stored record incl. `officer_id`, binding values, `idem_key`, reason required for REJECT/SEND_BACK | **PARTIAL** | no request type without the officer field, no `decided_by_role`; my API keeps its own body model (officer from the token) | optional: `decided_by_role`; the request split can stay API-local |
| 4 `Role` | `officer, analyst, admin` | **OK** | matches my local enum | none |
| 4 `UserPublic` / `AuthenticatedUser` | none | **MISSING** | users stay API-local until the store's users repository exists | decide where the user type lives (store vs contracts) |
| 5 error catalogue | `ErrorMeta(code, message, http_status, retryable)`; only `E-DEC-001..004` | **PARTIAL** | no `message_key`; no `E-AUTH-*`, `E-API-*`, `E-SYS-*`, `E-API-008`, `E-DEC-005`; my local table (21 codes) stays and must not contradict the 4 shared codes (it does not: same status and retryable) | add the codes and `message_key` |
| 6 `AuditEvent` | `seq, case_id, actor (required), action (free str), payload_json, prev_hash, hash, at` + frozen `compute_audit_hash` | **PARTIAL** | `action` is free text (no enum); `actor` is required, so a failed login by an unknown user needs a convention (proposal: `"anonymous"`); my typed fields go into `payload_json`; my DEV audit chain should switch to `compute_audit_hash` | add an `AuditAction` enum; confirm the `actor` convention |
| 8 parsed docs for identity and bureau | `KycPack`, `UdyamRecord`, `BureauReport` carry **only** `case_id, doc_id, ev_ids`; `LoanApplication` has `applicant_identifiers: tuple[str, ...]` | **MISSING** | the Credit-Risk agent cannot run any KYC/Udyam check or bureau factor: no name, PAN, GSTIN, Udyam number, enterprise class, report date, bureau score, DPD buckets, utilisation, enquiries, history months, date of commencement | Hansika's CCR-001 must add these fields (CCR-004 item 8 list); **highest-impact gap for Week 2** |
| 8 `CaseReader` reads | kyc_packs, udyam_records, bureau_reports, loan_applications, metrics, findings, objections | **OK** (methods) | the agent can read everything once the types have fields | none |
| 8 lifecycle signatures, users repository | not in contracts (store/orchestrator) | **OPEN** | dev services stay until Week 2 | Nikhil to publish with the store |
| 9 `UntrustedText` | none | **MISSING** | my API keeps its local `x-untrusted` marker | optional for v1.0 |
| 11 CCR-003 alignment | v0.1 did not pre-apply CCR-003 (`period` is a plain `str`, no `MONTHS` unit, no `None` value) | **DIFFERENT** | scorecard facts `MONTHS_COVERED`, vintage and history months have no unit (`DAYS` only) | add `MONTHS` (CCR-003/5) or confirm months travel as COUNT |
| ids | `CaseId` etc. = `^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$`; `EvidenceId` format identical to mine | **DIFFERENT** / **OK** | my API path pattern `^[A-Za-z0-9-]{1,64}$` is stricter than the contract (no `.`/`_`, allows 1-2 chars) | none: I adopt the contract pattern at v1.0 |
| enums `Severity`, `BlockerClass`, `DecisionKind`, `AgentName`, `FactBasis`, `AgentStatus` | present, same values as my local copies | **OK** | swap local enums for contract imports at v1.0 | none |

### 10.2 What I change on my side at v1.0 (Sun 6 Dec), whatever Nikhil decides
1. Import `Role`, `Severity`, `BlockerClass`, `DecisionKind`, `CaseStatus` from contracts; remap UI status labels; regenerate OpenAPI + TS types.
2. Adopt the contract id pattern for path parameters.
3. Map the API's error table onto `ERROR_CATALOGUE` for the shared `E-DEC-*` codes (same status/retryable already).
4. DEV audit chain: use `contracts.audit.compute_audit_hash`.
5. `ScoreResult` -> `RiskAssessment` adapter only if item 1 is accepted; otherwise keep `ScoreResult` local and report it in `AgentOutput.missing`.
6. Credit-Risk stub against `AgentOutput` (now possible: the type exists in v0.1).

### 10.3 Top asks for v1.0, in priority order
1. Fields on `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication` (with Hansika, CCR-001).
2. `RiskAssessment` + `AgentOutput.risk_assessment` + reader/writer methods; the 6 finding codes; `BOOL` unit and the 2 metric codes.
3. A case read model carrying `case_version`; `Objection.summary`.
4. Error codes `E-AUTH-*`, `E-API-*`, `E-SYS-*`, `E-API-008`, `E-DEC-005`; `AuditAction` enum.

## Nikhil's decision (accepted / changed / rejected) and date
_Pending._
| Item | Decision | Date |
|---|---|---|
| 1 `RiskAssessment`, `RiskFactorResult`, `RiskGrade`, `AgentOutput.risk_assessment`, `CaseReader.get_risk_assessment` | | |
| 2 `MetricUnit.BOOL` (int 0/1) and the CALCULATED formula-id question | | |
| 3 Credit-Risk finding codes, `params` keys, `KYC_IDENTITY_MISMATCH` as HARD (D8) | | |
| 4 Review-packet fields, `DecisionRequest` / `Decision` split, auth types | | |
| 5 Error catalogue shape and codes | | |
| 6 `AuditAction` enum and typed audit fields | | |
| 7 `config/app.yaml` keys (not a contract) | | |
| 8 Interface answers (lifecycle, users repo, metric questions, bureau/KYC fields, pricing keys) | | |
| 9 `UntrustedText` | | |
| 11 Evidence-rule wording shared with CCR-003/8 | | |
