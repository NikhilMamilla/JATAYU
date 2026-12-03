"""T-POL-90..: the adapter between the engine's types and contracts 0.2.3. Expected values are
written by hand, not derived from the code under test."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError
from tests.policy.policy_builders import rule_yaml

from saakshya.contracts.enums import RuleKind as ContractKind
from saakshya.contracts.policy import PolicyBundle as ContractBundle
from saakshya.kernel.policy import PolicyBundle, PolicyInvalid, evaluate
from saakshya.kernel.policy.contract_adapter import (
    KernelPolicyEngine,
    to_contract_bundle,
    to_contract_result,
    to_contract_results,
)

pytestmark = pytest.mark.unit

EV = "ev:AAAAAA:T:p001:r001"


def _bundle(load: object) -> PolicyBundle:
    return load(  # type: ignore[operator, no-any-return]
        rule_yaml("POL-BNC-001", "BOUNCE_COUNT", "LTE", "3"),
        rule_yaml(
            "POL-CSH-001", "CASH_DEPOSIT_SHARE", "LTE", '"0.40"', kind="SOFT", on_unknown="WARN"
        ),
    )


def test_t_pol_90_result_maps_field_by_field(load: object) -> None:
    bundle = _bundle(load)
    result = evaluate(bundle, {"BOUNCE_COUNT": 5}, {"BOUNCE_COUNT": [EV]})[0]
    out = to_contract_result(result)
    assert out.rule_id == "POL-BNC-001"
    assert out.outcome == "FAIL"
    assert out.kind is ContractKind.HARD
    assert out.value_shown == "5"
    assert out.threshold_shown == "LTE 3"
    assert out.input_ev_ids == (EV,)


def test_t_pol_91_unknown_stays_unknown_and_shows_why(load: object) -> None:
    out = to_contract_results(evaluate(_bundle(load), {}))
    by_rule = {r.rule_id: r for r in out}
    assert by_rule["POL-BNC-001"].outcome == "UNKNOWN"
    assert by_rule["POL-BNC-001"].value_shown == "unknown"
    assert by_rule["POL-CSH-001"].outcome == "UNKNOWN"  # SOFT with on_unknown WARN


def test_t_pol_92_wrong_type_is_shown_as_invalid(load: object) -> None:
    out = to_contract_results(evaluate(_bundle(load), {"BOUNCE_COUNT": True}))
    assert out[0].outcome == "UNKNOWN" and out[0].value_shown == "invalid"


def test_t_pol_93_malformed_evidence_id_is_rejected(load: object) -> None:
    result = evaluate(_bundle(load), {"BOUNCE_COUNT": 1}, {"BOUNCE_COUNT": ["not-an-ev-id"]})[0]
    with pytest.raises(ValidationError):
        to_contract_result(result)


def test_t_pol_94_bundle_keeps_hash_version_and_rule_params(load: object) -> None:
    bundle = _bundle(load)
    out = to_contract_bundle(bundle)
    assert out.policy_hash == bundle.policy_hash
    assert out.version == 1
    assert [r.rule_id for r in out.rules] == ["POL-BNC-001", "POL-CSH-001"]
    first, second = out.rules
    assert first.kind is ContractKind.HARD and second.kind is ContractKind.SOFT
    assert first.params["fact"] == "BOUNCE_COUNT"
    assert first.params["operator"] == "LTE"
    assert first.params["threshold"] == "3"
    assert first.params["stage"] == "PRE_STRUCTURING"
    assert first.params["on_unknown"] == "FAIL"
    assert second.params["threshold"] == "0.4"  # the loader normalises 0.40 to 0.4 (same hash)


def test_t_pol_95_list_threshold_is_comma_text(load: object) -> None:
    bundle = load(
        rule_yaml("POL-SEC-001", "SECTOR_CODE", "NOT_IN", "[ARMS, CRYPTO]"),
    )
    assert to_contract_bundle(bundle).rules[0].params["threshold"] == "ARMS,CRYPTO"


def test_t_pol_96_rule_without_threshold_has_no_threshold_param(load: object) -> None:
    bundle = load(rule_yaml("POL-KYC-001", "KYC_MATCH", "IS_TRUE"))
    assert "threshold" not in to_contract_bundle(bundle).rules[0].params


def test_t_pol_97_port_evaluates_and_converts_ratio_strings(load: object) -> None:
    bundle = _bundle(load)
    engine = KernelPolicyEngine(bundle)
    results = engine.evaluate(
        to_contract_bundle(bundle), {"BOUNCE_COUNT": 2, "CASH_DEPOSIT_SHARE": "0.41"}
    )
    by_rule = {r.rule_id: r for r in results}
    assert by_rule["POL-BNC-001"].outcome == "PASS"
    assert by_rule["POL-CSH-001"].outcome == "FAIL"  # 0.41 > 0.40
    assert by_rule["POL-CSH-001"].value_shown == "0.41"


def test_t_pol_98_port_bad_ratio_text_is_unknown_not_a_crash(load: object) -> None:
    bundle = _bundle(load)
    results = KernelPolicyEngine(bundle).evaluate(
        to_contract_bundle(bundle), {"BOUNCE_COUNT": 0, "CASH_DEPOSIT_SHARE": "abc"}
    )
    assert {r.rule_id: r.outcome for r in results}["POL-CSH-001"] == "UNKNOWN"


def test_t_pol_99_port_refuses_a_different_policy(load: object) -> None:
    bundle = _bundle(load)
    other = ContractBundle(policy_hash="b" * 64, version=1)
    with pytest.raises(PolicyInvalid):
        KernelPolicyEngine(bundle).evaluate(other, {})


def test_t_pol_100_decimal_threshold_text_has_no_exponent() -> None:
    from saakshya.kernel.policy.contract_adapter import _text

    assert _text(Decimal("0.40")) == "0.40"
    assert _text(True) == "true"
