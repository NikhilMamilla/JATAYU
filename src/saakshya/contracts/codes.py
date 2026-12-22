"""Code registries for metrics, findings, claims, policy rules, and objections, plus the
`validate_code` helper every writer/validator uses instead of accepting free text.

Owner: Nikhil. Owners extend their own registry through a CCR (architecture.md 8).
Allowed imports: pydantic and the standard library only.

Starter lists below are exactly the ones given in NIKHIL_WEEK01_MASTER.md 7.2 #8/#9 (metric and
finding codes). `RULE_CODES` stays open (no starter list is enforced on `PolicyRule.rule_id`:
the policy file is versioned data, CCR-002 item 3) — its only use is a test that the shipped v1
policy file's 15 ids are all in it. CCR-002 item 8 (contracts 0.2.4) gives `CLAIM_CODES` its
first starter list (17 codes, enforced on `Claim.claim_code`) and extends `OBJECTION_CODES` with
the Challenger's 11 deterministic checklist ids (`docs/architecture/challenger/
challenger_design.md` section 2 — copied verbatim, none invented); `AGENT_FAILED` stays the one
code that exempts an `Objection` from needing `ev_ids` (unchanged). `validate_code` returns
`False` for any code outside a registry — fail-closed by design, not a bug.
"""

from __future__ import annotations

from typing import Literal

CodeKind = Literal["metric", "finding", "claim", "rule", "objection"]

METRIC_CODES: frozenset[str] = frozenset(
    {
        "ABB",
        "TOTAL_INFLOW",
        "TOTAL_OUTFLOW",
        "TOTAL_INFLOW_ADJ",
        "NET_INFLOW",
        "MONTHLY_TURNOVER",
        "AVG_MONTHLY_TURNOVER",
        "CASH_DEPOSIT_SHARE",
        "EMI_OUTFLOW",
        "BOUNCE_COUNT",
        "MONTH_END_SPIKE_RATIO",
        "MONTHS_COVERED",
        "DSCR",
        "DSCR_BANK_PROXY",
        "DSCR_PROFORMA",
        "GST_TURNOVER",
        "BANK_TO_GST_RATIO",
        "ITR_TO_GST_RATIO",
        "FS_TO_GST_RATIO",
        "KYC_MATCH",
        "UDYAM_VALID",
        "INFLOW_CONCENTRATION",
        "CFADS_ANNUAL",
        "DEBT_SERVICE_ANNUAL",
    }
)
"""CCR-003 section 5's full table plus `AVG_MONTHLY_TURNOVER`/`DSCR_PROFORMA` (decisions A5) and
CCR-004 item 2's `KYC_MATCH`/`UDYAM_VALID` BOOL metrics (decisions B2). `INFLOW_CONCENTRATION`
(RATIO) added by CCR-002 item 10 (relayed to Sathwik, Week 2; UNKNOWN until he implements it).
`CFADS_ANNUAL`/`DEBT_SERVICE_ANNUAL` (PAISE, FY, one per run) added by CCR-006 (contracts 1.1.0).
Sathwik/Rishith extend further through a CCR."""

FINDING_CODES: frozenset[str] = frozenset(
    {
        "CIRCULAR_TRADING",
        "GST_BANK_MISMATCH",
        "GST_1_3B_MISMATCH",
        "ITR_MISMATCH",
        "FS_MISMATCH",
        "WINDOW_DRESSING",
        "ROUND_TRIPPING",
        "RELATED_PARTY",
        "REVERSAL_PATTERN",
        "BALANCE_BREAK",
        "HIDDEN_TEXT",
        "TAMPER_METADATA",
        "UNIT_ANOMALY",
        "MISSING_FILING",
        "CYCLE_SEARCH_TRUNCATED",
        "MULTIHOP_NOT_ASSESSABLE",
        "POSSIBLE_SAME_PARTY",
        "KYC_IDENTITY_MISMATCH",
        "KYC_IDENTITY_POSSIBLE",
        "UDYAM_INVALID",
        "BUREAU_MISSING_THIN_FILE",
        "BUREAU_STALE",
        "RISK_INCONCLUSIVE",
        "DOC_MISSING",
        "DOC_DUPLICATE",
        "DOC_TYPE_UNCERTAIN",
        "PAGE_SEQUENCE",
        "LOW_OCR_CONFIDENCE",
        "EXTRACTION_FAILED",
        "UNIT_SUSPECT",
        "PERIOD_GAP",
        "ACTIVE_CONTENT",
        "INJECTION_PHRASE",
        "POLICY_HARD_FAIL",
        "POLICY_SOFT_FAIL",
        "POLICY_UNKNOWN_FACT",
        "NO_FEASIBLE_STRUCTURE",
    }
)
"""Starter list (master.md 7.2 #9) plus CCR-003 section 6 and CCR-004 section 3's codes
(decisions A6, B3, v0.2), plus CCR-001 items 8-9's 11 Intake/ingestion codes (decisions,
contracts 0.2.3). Sathwik/Rishith extend further through a CCR."""

CLAIM_CODES: frozenset[str] = frozenset(
    {
        "CLAIM_REQUESTED_AMOUNT",
        "CLAIM_ABB",
        "CLAIM_INFLOW_TREND",
        "CLAIM_CASH_SHARE",
        "CLAIM_BOUNCES",
        "CLAIM_DSCR",
        "CLAIM_GST_BANK_RECON",
        "CLAIM_FRAUD_FLAG",
        "CLAIM_NO_FRAUD_SIGNALS",
        "CLAIM_RISK_GRADE",
        "CLAIM_POLICY_PASS_SUMMARY",
        "CLAIM_POLICY_FAIL",
        "CLAIM_PROPOSAL",
        "CLAIM_BINDING_CONSTRAINT",
        "CLAIM_OBJECTION_OPEN",
        "CLAIM_OBJECTION_ANSWERED",
        "CLAIM_MISSING_EVIDENCE",
    }
)
"""CCR-002 item 8's 17 codes (CAM Writer, owner: Saket). Enforced on `Claim.claim_code`."""

RULE_CODES: frozenset[str] = frozenset(
    {
        "POL-AMT-001",
        "POL-TEN-001",
        "POL-DSCR-001",
        "POL-BNC-001",
        "POL-KYC-001",
        "POL-UDY-001",
        "POL-SEC-001",
        "POL-RSK-001",
        "POL-FRD-001",
        "POL-VIN-001",
        "POL-BUR-001",
        "POL-BUR-002",
        "POL-REC-001",
        "POL-CSH-001",
        "POL-CON-001",
    }
)
"""CCR-002 item 8's 14 shipped v1 policy-file ids plus `POL-FRD-001` (CCR-007), 15 in all (Policy owner: Saket). NOT enforced on
`PolicyRule.rule_id` (CCR-002 item 3: the policy file is versioned data); used only by the test
that the shipped file's ids are all registered here."""

OBJECTION_CODES: frozenset[str] = frozenset(
    {
        "AGENT_FAILED",
        "CHK_POLICY_HARD",
        "CHK_CRITICAL_FINDING",
        "CHK_AGENT_FAILED",
        "CHK_AGENT_INCONCLUSIVE",
        "CHK_GST_MISSING",
        "CHK_FALLBACK_USED",
        "CHK_MISSING_MONTHS",
        "CHK_STALE_BUREAU",
        "CHK_NEAR_LIMIT",
        "CHK_CONTRADICTION",
        "CHK_BINDING_NOT_REQUESTED",
        "CHK_CAM_INSUFFICIENT_EVIDENCE",
        "CHK_SCAN_SIGNAL",
    }
)
"""`AGENT_FAILED` is the one "structural" code the master prompt names explicitly
(objections.py, master.md 7.2 #10: an `Objection` without `ev_ids` is invalid unless its code is
in this set). `CHK_CAM_INSUFFICIENT_EVIDENCE` (contracts 0.2.6, `challenger_design.md` section
3, the post-CAM checklist) is the second structural code: it is about the CAM as a whole, has no
single evidence id to cite, and inventing ids from deleted sentences would make the trace
arbitrary. Note the validator uses this whole set as the exempt set, so every code listed here
is currently exempt from `ev_ids`, including the 11 `CHK_*` ids below. The 11 `CHK_*` ids are the Challenger's deterministic Layer-1 checklist
(`challenger_design.md` section 2, CCR-002 item 8, owner: Saket) — copied verbatim, none
invented; they double as objection codes and are not in the structural (no-`ev_ids`) set.
`CHK_SCAN_SIGNAL` (contracts 1.4.0, CCR-008): an OVERRIDABLE objection for a scanner finding at MEDIUM or above, or
for a scan that failed or did not finish. One code only; the Challenger raises it, a model can never carry it."""

_REGISTRIES: dict[CodeKind, frozenset[str]] = {
    "metric": METRIC_CODES,
    "finding": FINDING_CODES,
    "claim": CLAIM_CODES,
    "rule": RULE_CODES,
    "objection": OBJECTION_CODES,
}


def validate_code(kind: CodeKind, code: str) -> bool:
    """Whether `code` is a known code of `kind`. Always `False` for a kind whose registry is
    still empty (see module docstring) — callers must not treat that as "anything goes"."""
    return code in _REGISTRIES[kind]
