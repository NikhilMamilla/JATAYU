"""Round-trip and invalid-example tests for codes.py and errors.py."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from saakshya.contracts.codes import CLAIM_CODES, OBJECTION_CODES, RULE_CODES, validate_code
from saakshya.contracts.errors import ERROR_CATALOGUE, ErrorSpec

pytestmark = pytest.mark.unit


def test_validate_code_accepts_starter_list_members() -> None:
    assert validate_code("metric", "DSCR") is True
    assert validate_code("finding", "CIRCULAR_TRADING") is True
    assert validate_code("objection", "AGENT_FAILED") is True


def test_validate_code_rejects_unknown() -> None:
    assert validate_code("metric", "NOT_A_REAL_METRIC") is False


def test_validate_code_fails_closed_on_unknown_claim_and_rule_codes() -> None:
    assert validate_code("claim", "ANYTHING") is False
    assert validate_code("rule", "ANYTHING") is False


def test_claim_codes_has_exactly_the_ccr002_item_8_list() -> None:
    """CCR-002 item 8: the 17 codes section 8 lists, no more, no fewer."""
    assert (
        frozenset(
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
        == CLAIM_CODES
    )


def test_rule_codes_matches_the_15_shipped_v1_policy_ids() -> None:
    """CCR-002 item 8 and CCR-007: the 15 ids in config/policy/lending_policy_v1.yaml. That file does not
    exist on this branch (Saket's own), so this asserts the set CCR-002 item 8 names instead —
    confirmed by reading the YAML on origin/feat/saket-llm-policy-cam, which matches exactly."""
    assert (
        frozenset(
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
        == RULE_CODES
    )


def test_objection_codes_adds_the_11_challenger_checklist_ids() -> None:
    """challenger_design.md section 2, copied verbatim; AGENT_FAILED stays from before."""
    assert (
        frozenset(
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
                "CHK_SCAN_SIGNAL",  # CCR-008 (contracts 1.4.0): a scanner finding for an officer to review
            }
        )
        == OBJECTION_CODES
    )


def test_chk_scan_signal_is_registered_once_as_an_objection_code_and_nowhere_else() -> None:
    """CCR-008: one new objection code and no second one; no finding, metric, claim or rule code changes.

    The count is not pinned: the next CCR code (`CHK_DOCUMENT_UNREAD`, decision 72) must not break this test. It
    asserts that the code is registered once and that the 13 codes that existed before CCR-008 are all still there."""
    before_ccr_008 = {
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
    }
    assert len(before_ccr_008) == 13 and before_ccr_008 <= OBJECTION_CODES
    assert "CHK_SCAN_SIGNAL" in OBJECTION_CODES
    assert validate_code("objection", "CHK_SCAN_SIGNAL")
    for kind in ("finding", "metric", "claim", "rule"):
        assert not validate_code(kind, "CHK_SCAN_SIGNAL")  # type: ignore[arg-type]
    assert (
        sum(code.startswith("CHK_SCAN") for code in OBJECTION_CODES) == 1
    )  # and no second scan code


def test_contract_version_is_at_least_1_4_0_the_release_of_ccr_008() -> None:
    """CCR-008 is contracts 1.4.0. Not pinned to equality: the next CCR bumps the version and must not break this."""
    from saakshya.contracts import CONTRACT_VERSION

    assert tuple(int(part) for part in CONTRACT_VERSION.split(".")) >= (1, 4, 0)


def test_error_catalogue_round_trip() -> None:
    spec = ERROR_CATALOGUE["E-DEC-001"]
    restored = ErrorSpec.model_validate_json(spec.model_dump_json())
    assert restored == spec


def test_error_catalogue_keys_match_their_own_code() -> None:
    for code, spec in ERROR_CATALOGUE.items():
        assert code == spec.code


def test_error_catalogue_message_keys_are_unique() -> None:
    message_keys = [spec.message_key for spec in ERROR_CATALOGUE.values()]
    assert len(message_keys) == len(set(message_keys))


def test_error_catalogue_has_every_ccr004_code() -> None:
    expected = {
        "E-DEC-001",
        "E-DEC-002",
        "E-DEC-003",
        "E-DEC-004",
        "E-DEC-005",
        "E-DEC-006",
        "E-DEC-007",
        "E-DEC-008",
        "E-AUTH-001",
        "E-AUTH-002",
        "E-AUTH-003",
        "E-AUTH-004",
        "E-AUTH-005",
        "E-AUTH-006",
        "E-API-001",
        "E-API-002",
        "E-API-003",
        "E-API-004",
        "E-API-005",
        "E-API-006",
        "E-API-007",
        "E-API-008",
        "E-SYS-001",
        "E-SYS-002",
    }
    assert expected <= set(ERROR_CATALOGUE)


def test_error_spec_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        ErrorSpec.model_validate(
            {
                "code": "E-DEC-001",
                "http_status": 409,
                "retryable": False,
                "message_key": "x",
                "extra": 1,
            }
        )


def test_error_spec_rejects_bad_code_pattern() -> None:
    with pytest.raises(ValueError):
        ErrorSpec(code="bad-code", http_status=409, retryable=False, message_key="x")


def test_error_catalogue_has_every_ccr002_llm_and_pol_code() -> None:
    expected = {
        "E-LLM-001",
        "E-LLM-002",
        "E-LLM-003",
        "E-LLM-004",
        "E-LLM-005",
        "E-LLM-006",
        "E-LLM-007",
        "E-LLM-008",
        "E-POL-001",
        "E-POL-002",
        "E-POL-003",
        "E-POL-004",
        "E-POL-005",
        "E-POL-006",
        "E-POL-007",
        "E-POL-008",
    }
    assert expected <= set(ERROR_CATALOGUE)


def test_e_llm_retryable_flags_match_ccr002_item_9() -> None:
    assert ERROR_CATALOGUE["E-LLM-001"].retryable is True
    assert ERROR_CATALOGUE["E-LLM-002"].retryable is True
    for code in ("E-LLM-003", "E-LLM-004", "E-LLM-005", "E-LLM-006", "E-LLM-007", "E-LLM-008"):
        assert ERROR_CATALOGUE[code].retryable is False


def test_e_llm_008_prompt_invalid_is_a_non_retryable_500() -> None:
    """R-SK-05 (contracts 1.2.0): the next free E-LLM number, with no gap before it."""
    spec = ERROR_CATALOGUE["E-LLM-008"]
    assert (spec.http_status, spec.retryable, spec.message_key) == (
        500,
        False,
        "llm.prompt_invalid",
    )
    numbers = sorted(int(c[-3:]) for c in ERROR_CATALOGUE if c.startswith("E-LLM-"))
    assert numbers == list(range(1, 9))


def test_e_ing_012_account_conflict_is_a_non_retryable_422() -> None:
    """R-HK-14 (contracts 1.3.0): the next free E-ING number, with no gap before it."""
    spec = ERROR_CATALOGUE["E-ING-012"]
    assert (spec.http_status, spec.retryable, spec.message_key) == (
        422,
        False,
        "ingest.account_conflict",
    )
    numbers = sorted(int(c[-3:]) for c in ERROR_CATALOGUE if c.startswith("E-ING-"))
    assert numbers == list(range(1, 13))


def test_every_e_pol_code_is_non_retryable() -> None:
    for code, spec in ERROR_CATALOGUE.items():
        if code.startswith("E-POL-"):
            assert spec.retryable is False, code


def test_every_code_named_in_the_challenger_design_is_registered() -> None:
    """Sections 2 (checklist ids) and 3 (post-CAM) of challenger_design.md name these codes."""
    from pathlib import Path

    design = (
        Path(__file__).resolve().parents[2] / "docs/architecture/challenger/challenger_design.md"
    ).read_text(encoding="utf-8")
    import re

    named = set(re.findall(r"CHK_[A-Z_]+", design))
    assert named, "no CHK_ ids found in the design: the regex or the path is wrong"
    assert named <= OBJECTION_CODES, sorted(named - OBJECTION_CODES)


def test_cam_insufficient_evidence_needs_no_ev_ids() -> None:
    from saakshya.contracts.enums import AgentName, BlockerClass, ObjectionStatus, Severity
    from saakshya.contracts.objections import Objection

    objection = Objection(
        objection_id="OBJ-CAMINS1",
        code="CHK_CAM_INSUFFICIENT_EVIDENCE",
        severity=Severity.HIGH,
        blocker_class=BlockerClass.OVERRIDABLE,
        owner_agent=AgentName.CAM_WRITER,
        raised_by=AgentName.CHALLENGER,
        summary="too many sentences deleted",
        status=ObjectionStatus.OPEN,
    )
    assert objection.ev_ids == ()


def test_ccr_007_the_fraud_rule_is_a_registered_rule_code() -> None:
    assert validate_code("rule", "POL-FRD-001") is True
    assert validate_code("rule", "POL-NOT-A-RULE") is False


def test_ccr_007_the_shipped_policy_file_and_rule_codes_match_in_both_directions() -> None:
    """A rule added to the file without a registry entry, or the reverse, fails here."""
    path = Path(__file__).resolve().parents[2] / "config" / "policy" / "lending_policy_v1.yaml"
    shipped = {r["id"] for r in yaml.safe_load(path.read_text(encoding="utf-8"))["rules"]}
    assert shipped - RULE_CODES == set(), "in the policy file, not in RULE_CODES"
    assert RULE_CODES - shipped == set(), "in RULE_CODES, not in the policy file"
