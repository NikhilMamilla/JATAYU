"""Finding: one detector output, severity-rated and evidence-traced.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape per CCR-003 items 4, 6 and 8 and CCR-004 item 3
(decisions A4, A6, A8, B3, v0.2): `Finding.txn_ids` is removed (transaction references are the
kind-T ids in `ev_ids`); `params` allows `bool` values; the evidence rule is now keyed on
`basis`, not on `agent == FRAUD`, so Credit-Risk's CONTRADICTION/INFERRED findings are covered
too (decisions B3/11); `ev_ids` is capped at 60; a `POSSIBLE` party match caps severity at
MEDIUM; and `FINDING_CODE_META` carries each code's required `params` keys and, for the
evidence-scarce Credit-Risk codes, `min_ev_ids`/`min_distinct_docs`.
"""

from __future__ import annotations

from typing import NamedTuple, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import validate_code
from saakshya.contracts.enums import AgentName, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.errors import ERROR_CATALOGUE
from saakshya.contracts.ids import EvidenceId, FindingId, parse_ev_id

FindingParamValue = str | int | bool
_EV_IDS_CAP = 60

_DOCUMENT_COMPARISON_CODES = frozenset(
    {"GST_1_3B_MISMATCH", "ITR_MISMATCH", "FS_MISMATCH", "UNIT_ANOMALY"}
)


class FindingCodeMeta(NamedTuple):
    """Per-code contract metadata: required `params` keys with their exact Python type, plus the
    Credit-Risk evidence floors (CCR-004 item 3) and, since contracts 0.2.3 (CCR-001 item 8), the
    evidence kinds required of `ev_ids`. A code absent from `FINDING_CODE_META` has no required
    params and no evidence floor beyond the shared basis-based rule."""

    required_params: dict[str, type]
    min_ev_ids: int = 0
    min_distinct_docs: int = 0
    required_ev_kinds: frozenset[str] | None = None
    """When set, replaces the basis-default evidence-kind rule for this code (CCR-001 item 8):
    `_evidence_rule_by_basis` requires at least one `ev_ids` entry of one of these kinds instead
    of the kind-T/kind-F default. `None` falls back to that default."""


FINDING_CODE_META: dict[str, FindingCodeMeta] = {
    "CIRCULAR_TRADING": FindingCodeMeta(
        {
            "cycle_len": int,
            "cycle_party_keys": str,
            "cycle_total_paise": int,
            "amount_spread_bp": int,
            "elapsed_days": int,
            "match_level": str,
        }
    ),
    "ROUND_TRIPPING": FindingCodeMeta(
        {
            "party_key": str,
            "pair_count": int,
            "total_paise": int,
            "share_of_turnover_bp": int,
            "window_days": int,
            "match_level": str,
        }
    ),
    "GST_BANK_MISMATCH": FindingCodeMeta(
        {
            "period_label": str,
            "gst_paise": int,
            "bank_paise": int,
            "ratio_bp": int,
            "tolerance_bp": int,
            "direction": str,
            "adjusted": bool,
        }
    ),
    "GST_1_3B_MISMATCH": FindingCodeMeta(
        {
            "period_label": str,
            "gstr1_paise": int,
            "gstr3b_paise": int,
            "ratio_bp": int,
            "tolerance_bp": int,
        }
    ),
    "ITR_MISMATCH": FindingCodeMeta(
        {
            "fy_label": str,
            "itr_paise": int,
            "gst_paise": int,
            "ratio_bp": int,
            "tolerance_bp": int,
            "direction": str,
        }
    ),
    "FS_MISMATCH": FindingCodeMeta(
        {
            "fy_label": str,
            "fs_paise": int,
            "gst_paise": int,
            "ratio_bp": int,
            "tolerance_bp": int,
            "direction": str,
        }
    ),
    "WINDOW_DRESSING": FindingCodeMeta(
        {
            "period_label": str,
            "spike_share_bp": int,
            "spike_credit_paise": int,
            "reversed_out_paise": int,
            "last_days": int,
        }
    ),
    "RELATED_PARTY": FindingCodeMeta(
        {
            "party_key": str,
            "role": str,
            "inflow_share_bp": int,
            "outflow_share_bp": int,
            "match_level": str,
        }
    ),
    "REVERSAL_PATTERN": FindingCodeMeta(
        {
            "reversal_count": int,
            "reversed_paise": int,
            "share_of_credits_bp": int,
            "near_period_end_count": int,
        }
    ),
    # UNIT_ANOMALY (Fraud/Cash-Flow, cross-document): an implausible ratio between two documents'
    # totals, e.g. one in lakh and one in rupees. Distinct from UNIT_SUSPECT below (Intake,
    # parse-time, one document).
    "UNIT_ANOMALY": FindingCodeMeta({"pair": str, "ratio_bp": int, "suspected_factor": int}),
    "MISSING_FILING": FindingCodeMeta({"form": str, "period_label": str}),
    "CYCLE_SEARCH_TRUNCATED": FindingCodeMeta(
        {
            "ops_used": int,
            "cycles_found": int,
            "budget_kind": str,
            "reproducible": bool,
        }
    ),
    "MULTIHOP_NOT_ASSESSABLE": FindingCodeMeta({"accounts_in_case": int}),
    "POSSIBLE_SAME_PARTY": FindingCodeMeta(
        {"left_key": str, "right_key": str, "score_bp": int, "method": str}
    ),
    "KYC_IDENTITY_MISMATCH": FindingCodeMeta(
        {"field": str, "doc_pair": str}, min_ev_ids=2, min_distinct_docs=2
    ),
    "KYC_IDENTITY_POSSIBLE": FindingCodeMeta(
        {"field": str, "doc_pair": str, "match_level": str}, min_ev_ids=2, min_distinct_docs=2
    ),
    "UDYAM_INVALID": FindingCodeMeta({"failed_check": str}, min_ev_ids=1),
    "BUREAU_MISSING_THIN_FILE": FindingCodeMeta({"history_months": int}),
    "BUREAU_STALE": FindingCodeMeta({"report_age_days": int, "limit_days": int}, min_ev_ids=1),
    "RISK_INCONCLUSIVE": FindingCodeMeta({"scored_weight_pct": int, "min_scored_weight_pct": int}),
    # CCR-002 item 4: same pattern as KYC_IDENTITY_MISMATCH/UDYAM_INVALID/RISK_INCONCLUSIVE above
    # — no required_ev_kinds override. When evidence is available it falls through to the
    # basis-level rule (CONTRADICTION/INFERRED accepts kind-T or kind-F, which covers the
    # metric/field evidence a policy rule judged); with none available the finding uses basis
    # MISSING with its own no_txn_reason param instead.
    "POLICY_HARD_FAIL": FindingCodeMeta({"rule_id": str, "clause_ref": str}),
    "POLICY_SOFT_FAIL": FindingCodeMeta({"rule_id": str, "clause_ref": str}),
    "POLICY_UNKNOWN_FACT": FindingCodeMeta({"fact_code": str, "rule_id": str}),
    "NO_FEASIBLE_STRUCTURE": FindingCodeMeta({}),
    "BALANCE_BREAK": FindingCodeMeta(
        {
            "break_kind": str,
            "stated_paise": int,
            "computed_paise": int,
            "diff_paise": int,
        },
        required_ev_kinds=frozenset({"T", "F"}),
    ),
    "HIDDEN_TEXT": FindingCodeMeta(
        {"signal_kind": str, "signal_count": int}, required_ev_kinds=frozenset({"S"})
    ),
    "TAMPER_METADATA": FindingCodeMeta(
        {"signal_kind": str, "signal_count": int}, required_ev_kinds=frozenset({"S"})
    ),
    "ACTIVE_CONTENT": FindingCodeMeta({"signal_kind": str}, required_ev_kinds=frozenset({"S"})),
    "INJECTION_PHRASE": FindingCodeMeta({"phrase_id": str}, required_ev_kinds=frozenset({"S"})),
    "DOC_MISSING": FindingCodeMeta({"doc_type": str, "no_txn_reason": str}),
    "DOC_DUPLICATE": FindingCodeMeta(
        {"dup_kind": str, "other_doc_short": str}, required_ev_kinds=frozenset({"P"})
    ),
    "DOC_TYPE_UNCERTAIN": FindingCodeMeta(
        {"slot": str, "best_type": str, "confidence_pct": int, "classified_by": str},
        required_ev_kinds=frozenset({"P"}),
    ),
    "PAGE_SEQUENCE": FindingCodeMeta(
        {"issue": str, "printed_numbers": str}, required_ev_kinds=frozenset({"P"})
    ),
    "LOW_OCR_CONFIDENCE": FindingCodeMeta(
        {"pages_low": int, "min_confidence_pct": int}, required_ev_kinds=frozenset({"P"})
    ),
    # Amendment A-9: no_txn_reason is dropped from EXTRACTION_FAILED's own required params —
    # no consumer reads its value (only `_evidence_rule_by_basis`'s universal MISSING-basis
    # presence check does, shared by every MISSING finding, not specific to this code), so
    # listing it here only re-declared it as a free-text field, which A-3 already ruled out.
    # error_code remains the one required, validated param.
    "EXTRACTION_FAILED": FindingCodeMeta({"stage": str, "error_code": str}),
    # UNIT_SUSPECT (Intake, parse-time, one document): a unit marker missing, conflicting or
    # implausible on one line. Distinct from UNIT_ANOMALY above (Fraud/Cash-Flow, cross-document).
    "UNIT_SUSPECT": FindingCodeMeta(
        {"field": str, "unit_as_written": str}, required_ev_kinds=frozenset({"F", "T"})
    ),
    "PERIOD_GAP": FindingCodeMeta(
        {"doc_type": str, "from_label": str, "to_label": str, "no_txn_reason": str}
    ),
}


class Finding(BaseModel):
    """One finding. Producer: any detecting agent. Consumer: Challenger, CAM, decision.

    Evidence rule (decisions A6/11, shared by CCR-003 and CCR-004): a `RISK_INDICATOR` finding
    must cite at least one kind-T id, except the document-comparison codes, which must cite at
    least one kind-F id. A `CONTRADICTION` or `INFERRED` finding must cite at least one kind-T
    or kind-F id. A `MISSING` finding must carry `params["no_txn_reason"]` and may have no
    ev_ids. A `POSSIBLE` party match (`params["match_level"] == "POSSIBLE"`) caps severity at
    MEDIUM (decision A4)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    finding_id: FindingId
    code: str = Field(min_length=1)
    severity: Severity
    basis: FactBasis
    agent: AgentName
    run_no: int = Field(ge=1)
    summary: str
    params: dict[str, FindingParamValue] = Field(default_factory=dict)
    ev_ids: tuple[EvidenceId, ...] = Field(default=(), max_length=_EV_IDS_CAP)
    status: ObjectionStatus = ObjectionStatus.OPEN

    @model_validator(mode="after")
    def _code_is_registered(self) -> Self:
        if not validate_code("finding", self.code):
            raise ValueError(f"unknown finding code: {self.code!r}")
        return self

    @model_validator(mode="after")
    def _evidence_rule_by_basis(self) -> Self:
        kinds = {parse_ev_id(ev).kind for ev in self.ev_ids}
        if self.basis == FactBasis.MISSING:
            if "no_txn_reason" not in self.params:
                raise ValueError("a MISSING finding must carry params['no_txn_reason']")
            return self
        required = FINDING_CODE_META.get(self.code)
        required_ev_kinds = required.required_ev_kinds if required is not None else None
        if required_ev_kinds is not None:
            if not kinds & required_ev_kinds:
                raise ValueError(
                    f"finding code {self.code!r} must cite at least one evidence id of kind "
                    f"{sorted(required_ev_kinds)}"
                )
            return self
        if self.basis == FactBasis.RISK_INDICATOR:
            if self.code in _DOCUMENT_COMPARISON_CODES:
                if "F" not in kinds:
                    raise ValueError(
                        f"document-comparison code {self.code!r} must cite at least one "
                        "kind-F evidence id"
                    )
            elif "T" not in kinds:
                raise ValueError(
                    "a RISK_INDICATOR finding must cite at least one kind-T evidence id"
                )
            return self
        if self.basis in (FactBasis.CONTRADICTION, FactBasis.INFERRED):
            if not kinds & {"T", "F"}:
                raise ValueError(
                    "a CONTRADICTION or INFERRED finding must cite at least one "
                    "kind-T or kind-F evidence id"
                )
            return self
        return self

    @model_validator(mode="after")
    def _possible_match_caps_severity_at_medium(self) -> Self:
        if self.params.get("match_level") == "POSSIBLE":
            medium_or_below = (Severity.INFO, Severity.LOW, Severity.MEDIUM)
            if self.severity not in medium_or_below:
                raise ValueError("a POSSIBLE party match must have severity <= MEDIUM")
        return self

    @model_validator(mode="after")
    def _code_params_match_registry_metadata(self) -> Self:
        meta = FINDING_CODE_META.get(self.code)
        if meta is None:
            return self
        for key, expected_type in meta.required_params.items():
            if key not in self.params:
                raise ValueError(f"finding code {self.code!r} requires params[{key!r}]")
            if type(self.params[key]) is not expected_type:
                raise ValueError(
                    f"finding code {self.code!r} params[{key!r}] must be {expected_type.__name__}"
                )
        if meta.min_ev_ids and len(self.ev_ids) < meta.min_ev_ids:
            raise ValueError(
                f"finding code {self.code!r} requires at least {meta.min_ev_ids} ev_ids"
            )
        if meta.min_distinct_docs:
            distinct_docs = {parse_ev_id(ev).doc_short for ev in self.ev_ids}
            if len(distinct_docs) < meta.min_distinct_docs:
                raise ValueError(
                    f"finding code {self.code!r} requires evidence from at least "
                    f"{meta.min_distinct_docs} distinct documents"
                )
        return self

    @model_validator(mode="after")
    def _extraction_failed_error_code_is_registered(self) -> Self:
        """Amendment A-3 (3 Dec 2026): `EXTRACTION_FAILED.params['error_code']` must be a real
        `ERROR_CATALOGUE` key — no free-text reason field."""
        if self.code == "EXTRACTION_FAILED":
            error_code = self.params.get("error_code")
            if error_code not in ERROR_CATALOGUE:
                raise ValueError(
                    f"EXTRACTION_FAILED params['error_code'] {error_code!r} is not in "
                    "ERROR_CATALOGUE"
                )
        return self
