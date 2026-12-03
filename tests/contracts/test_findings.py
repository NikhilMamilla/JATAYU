"""Round-trip and invalid-example tests for findings.py (CCR-003 items 4/6/8, CCR-004 item 3)."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, FactBasis, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id

pytestmark = pytest.mark.unit

_FINDING_ID = "66666666-6666-6666-6666-666666666666"
_TXN_EV_ID = make_ev_id("f" * 64, "T", 0, 0)
_FIELD_EV_ID = make_ev_id("f" * 64, "F", 0, 0)
_FIELD_EV_ID_2 = make_ev_id("a" * 64, "F", 0, 0)


def _finding(**overrides: object) -> Finding:
    fields: dict[str, object] = {
        "finding_id": _FINDING_ID,
        "code": "CIRCULAR_TRADING",
        "severity": Severity.HIGH,
        "basis": FactBasis.RISK_INDICATOR,
        "agent": AgentName.FRAUD,
        "run_no": 1,
        "summary": "possible circular trading",
        "params": {
            "cycle_len": 3,
            "cycle_party_keys": "A>B>C",
            "cycle_total_paise": 100,
            "amount_spread_bp": 100,
            "elapsed_days": 10,
            "match_level": "EXACT",
        },
        "ev_ids": (_TXN_EV_ID,),
    }
    fields.update(overrides)
    return Finding.model_validate(fields)


def test_finding_round_trip() -> None:
    original = _finding()
    restored = Finding.model_validate_json(original.model_dump_json())
    assert restored == original
    assert original.status == ObjectionStatus.OPEN


def test_finding_rejects_unknown_code() -> None:
    with pytest.raises(ValueError):
        _finding(code="NOT_A_REAL_FINDING")


def test_finding_has_no_txn_ids_field() -> None:
    assert "txn_ids" not in _finding().model_dump()


def test_risk_indicator_without_txn_evidence_rejected() -> None:
    with pytest.raises(ValueError, match="kind-T"):
        _finding(ev_ids=(_FIELD_EV_ID,))


_SCAN_EV_ID = make_ev_id("f" * 64, "S", 3, 1)


def _scan_finding(code: str, **overrides: object) -> Finding:
    extra_params = {
        "HIDDEN_TEXT": {"signal_kind": "HIDDEN_TEXT_WHITE", "signal_count": 1},
        "TAMPER_METADATA": {"signal_kind": "METADATA_ANOMALY", "signal_count": 1},
        "ACTIVE_CONTENT": {"signal_kind": "JAVASCRIPT_ACTION"},
        "INJECTION_PHRASE": {"phrase_id": "P1"},
    }[code]
    fields: dict[str, object] = {"code": code, "params": extra_params, "ev_ids": (_SCAN_EV_ID,)}
    fields.update(overrides)
    return _finding(**fields)


@pytest.mark.parametrize(
    "code", ["HIDDEN_TEXT", "TAMPER_METADATA", "ACTIVE_CONTENT", "INJECTION_PHRASE"]
)
def test_scan_finding_with_only_kind_s_evidence_validates(code: str) -> None:
    finding = _scan_finding(code)
    assert finding.ev_ids == (_SCAN_EV_ID,)


@pytest.mark.parametrize(
    "code", ["HIDDEN_TEXT", "TAMPER_METADATA", "ACTIVE_CONTENT", "INJECTION_PHRASE"]
)
def test_scan_finding_with_only_kind_t_evidence_rejected(code: str) -> None:
    with pytest.raises(ValueError, match="kind"):
        _scan_finding(code, ev_ids=(_TXN_EV_ID,))


def test_balance_break_requires_t_or_f_evidence() -> None:
    params = {
        "break_kind": "ROW",
        "stated_paise": 100,
        "computed_paise": 200,
        "diff_paise": 100,
    }
    with pytest.raises(ValueError, match="kind"):
        _finding(code="BALANCE_BREAK", params=params, ev_ids=(_SCAN_EV_ID,))
    assert _finding(code="BALANCE_BREAK", params=params, ev_ids=(_TXN_EV_ID,)).code == (
        "BALANCE_BREAK"
    )


def _extraction_failed(**overrides: object) -> Finding:
    params = overrides.pop("params", None) or {
        "stage": "TABLE",
        "no_txn_reason": "EXTRACTION_FAILED",
        "error_code": "E-DEC-001",
    }
    return _finding(
        code="EXTRACTION_FAILED",
        basis=FactBasis.MISSING,
        ev_ids=(),
        params=params,
        **overrides,
    )


def test_extraction_failed_with_registered_error_code_accepted() -> None:
    assert _extraction_failed().params["error_code"] == "E-DEC-001"


def test_extraction_failed_without_error_code_rejected() -> None:
    with pytest.raises(ValueError, match="error_code"):
        _extraction_failed(params={"stage": "TABLE", "no_txn_reason": "EXTRACTION_FAILED"})


def test_extraction_failed_with_unknown_error_code_rejected() -> None:
    with pytest.raises(ValueError, match="ERROR_CATALOGUE"):
        _extraction_failed(
            params={
                "stage": "TABLE",
                "no_txn_reason": "EXTRACTION_FAILED",
                "error_code": "E-NOT-REAL",
            }
        )


def test_extraction_failed_no_txn_reason_is_not_a_required_or_validated_param() -> None:
    """Amendment A-9: `no_txn_reason` is dropped from `EXTRACTION_FAILED`'s own required
    params — any string value is accepted (it is not EXTRACTION_FAILED-specific free text; the
    MISSING-basis rule below still requires the key to be present, for every MISSING finding)."""
    from saakshya.contracts.findings import FINDING_CODE_META

    assert "no_txn_reason" not in FINDING_CODE_META["EXTRACTION_FAILED"].required_params
    finding = _extraction_failed(
        params={
            "stage": "TABLE",
            "no_txn_reason": "anything at all, not validated",
            "error_code": "E-DEC-001",
        }
    )
    assert finding.params["no_txn_reason"] == "anything at all, not validated"


def test_extraction_failed_still_requires_no_txn_reason_present_via_missing_basis_rule() -> None:
    with pytest.raises(ValueError, match="no_txn_reason"):
        _extraction_failed(params={"stage": "TABLE", "error_code": "E-DEC-001"})


def test_document_comparison_code_requires_field_evidence() -> None:
    with pytest.raises(ValueError, match="kind-F"):
        _finding(
            code="GST_1_3B_MISMATCH",
            params={
                "period_label": "2026-11",
                "gstr1_paise": 1,
                "gstr3b_paise": 1,
                "ratio_bp": 1,
                "tolerance_bp": 1,
            },
            ev_ids=(_TXN_EV_ID,),
        )


def test_document_comparison_code_accepts_field_evidence() -> None:
    f = _finding(
        code="GST_1_3B_MISMATCH",
        params={
            "period_label": "2026-11",
            "gstr1_paise": 1,
            "gstr3b_paise": 1,
            "ratio_bp": 1,
            "tolerance_bp": 1,
        },
        ev_ids=(_FIELD_EV_ID,),
    )
    assert f.ev_ids == (_FIELD_EV_ID,)


def test_missing_basis_requires_no_txn_reason() -> None:
    with pytest.raises(ValueError, match="no_txn_reason"):
        _finding(
            code="MISSING_FILING",
            basis=FactBasis.MISSING,
            ev_ids=(),
            params={"form": "GSTR3B", "period_label": "2026-11"},
        )


def test_missing_basis_with_reason_allowed_and_no_ev_ids() -> None:
    f = _finding(
        code="MISSING_FILING",
        basis=FactBasis.MISSING,
        ev_ids=(),
        params={"form": "GSTR3B", "period_label": "2026-11", "no_txn_reason": "MISSING_DOCUMENT"},
    )
    assert f.ev_ids == ()


def test_contradiction_finding_accepts_field_evidence() -> None:
    f = _finding(
        code="UNIT_ANOMALY",
        basis=FactBasis.CONTRADICTION,
        params={"pair": "GST>BANK", "ratio_bp": 100, "suspected_factor": 1000},
        ev_ids=(_FIELD_EV_ID,),
    )
    assert f.basis == FactBasis.CONTRADICTION


def test_contradiction_finding_without_any_evidence_rejected() -> None:
    with pytest.raises(ValueError, match="kind-T or kind-F"):
        _finding(
            code="UNIT_ANOMALY",
            basis=FactBasis.CONTRADICTION,
            params={"pair": "GST>BANK", "ratio_bp": 100, "suspected_factor": 1000},
            ev_ids=(),
        )


def test_possible_match_caps_severity_at_medium() -> None:
    with pytest.raises(ValueError, match="POSSIBLE"):
        _finding(
            severity=Severity.HIGH,
            params={
                "cycle_len": 3,
                "cycle_party_keys": "A>B>C",
                "cycle_total_paise": 100,
                "amount_spread_bp": 100,
                "elapsed_days": 10,
                "match_level": "POSSIBLE",
            },
        )


def test_possible_match_at_medium_severity_allowed() -> None:
    f = _finding(
        severity=Severity.MEDIUM,
        params={
            "cycle_len": 3,
            "cycle_party_keys": "A>B>C",
            "cycle_total_paise": 100,
            "amount_spread_bp": 100,
            "elapsed_days": 10,
            "match_level": "POSSIBLE",
        },
    )
    assert f.severity == Severity.MEDIUM


def test_ev_ids_over_cap_rejected() -> None:
    many_ids = tuple(make_ev_id("b" * 64, "T", 0, i) for i in range(61))
    with pytest.raises(ValueError):
        _finding(ev_ids=many_ids)


def test_ev_ids_at_cap_allowed() -> None:
    ids = tuple(make_ev_id("b" * 64, "T", 0, i) for i in range(60))
    f = _finding(ev_ids=ids)
    assert len(f.ev_ids) == 60


def test_required_param_wrong_type_rejected() -> None:
    with pytest.raises(ValueError, match="cycle_len"):
        _finding(params={"cycle_len": "3"})


def test_required_param_missing_rejected() -> None:
    with pytest.raises(ValueError, match="requires params"):
        _finding(params={})


def test_kyc_identity_mismatch_requires_two_distinct_documents() -> None:
    with pytest.raises(ValueError, match="distinct documents"):
        _finding(
            code="KYC_IDENTITY_MISMATCH",
            basis=FactBasis.CONTRADICTION,
            params={"field": "PAN", "doc_pair": "APPLICATION>KYC"},
            ev_ids=(_FIELD_EV_ID, make_ev_id("f" * 64, "F", 0, 1)),
        )


def test_kyc_identity_mismatch_with_two_documents_accepted() -> None:
    f = _finding(
        code="KYC_IDENTITY_MISMATCH",
        basis=FactBasis.CONTRADICTION,
        params={"field": "PAN", "doc_pair": "APPLICATION>KYC"},
        ev_ids=(_FIELD_EV_ID, _FIELD_EV_ID_2),
    )
    assert f.code == "KYC_IDENTITY_MISMATCH"


def test_risk_inconclusive_needs_no_txn_reason() -> None:
    with pytest.raises(ValueError, match="no_txn_reason"):
        _finding(
            code="RISK_INCONCLUSIVE",
            basis=FactBasis.MISSING,
            ev_ids=(),
            params={"scored_weight_pct": 40, "min_scored_weight_pct": 70},
        )
