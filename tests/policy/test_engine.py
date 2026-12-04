"""T-POL-01..: evaluation semantics. Every operator: pass, fail, boundary, unknown, wrong type."""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal

import pytest
from tests.policy.policy_builders import rule_yaml

from saakshya.kernel.policy import PolicyBundle, blocking, evaluate
from saakshya.kernel.policy.schema import Outcome, PolicyStage, ReasonCode

pytestmark = pytest.mark.unit
Loader = Callable[..., PolicyBundle]


def one(bundle: PolicyBundle, facts: dict[str, object]) -> tuple[Outcome, ReasonCode]:
    (result,) = evaluate(bundle, facts)
    return result.outcome, result.reason_code


# (fact, operator, threshold yaml, passing value, failing value, boundary-pass, boundary-fail)
NUMERIC_CASES = [
    ("PROPOSED_AMOUNT", "LTE", "1000", 999, 1001, 1000, 1001),
    ("PROPOSED_AMOUNT", "GTE", "1000", 1001, 999, 1000, 999),
    ("PROPOSED_AMOUNT", "LT", "1000", 999, 1000, 999, 1000),
    ("PROPOSED_AMOUNT", "GT", "1000", 1001, 1000, 1001, 1000),
    ("PROPOSED_AMOUNT", "EQ", "1000", 1000, 1001, 1000, 999),
    ("DSCR", "GTE", '"1.25"', Decimal("1.26"), Decimal("1.24"), Decimal("1.25"), Decimal("1.2499")),
    ("DSCR", "LTE", '"1.25"', Decimal("1.24"), Decimal("1.26"), Decimal("1.25"), Decimal("1.2501")),
    ("DSCR", "LT", '"1.25"', Decimal("1.24"), Decimal("1.25"), Decimal("1.24"), Decimal("1.25")),
    ("DSCR", "GT", '"1.25"', Decimal("1.26"), Decimal("1.25"), Decimal("1.26"), Decimal("1.25")),
]


@pytest.mark.parametrize(("fact", "op", "thr", "good", "bad", "edge_ok", "edge_bad"), NUMERIC_CASES)
def test_t_pol_01_numeric_operators(
    load: Loader,
    fact: str,
    op: str,
    thr: str,
    good: object,
    bad: object,
    edge_ok: object,
    edge_bad: object,
) -> None:
    bundle = load(rule_yaml("POL-X-001", fact, op, thr))
    assert one(bundle, {fact: good}) == (Outcome.PASS, ReasonCode.PASS)
    assert one(bundle, {fact: bad}) == (Outcome.FAIL, ReasonCode.FAIL_THRESHOLD)
    assert one(bundle, {fact: edge_ok})[0] is Outcome.PASS
    assert one(bundle, {fact: edge_bad})[0] is Outcome.FAIL


def test_t_pol_02_off_by_one_paise_boundary(load: Loader) -> None:
    bundle = load(rule_yaml("POL-X-001", "PROPOSED_AMOUNT", "LTE", "500000000"))
    assert one(bundle, {"PROPOSED_AMOUNT": 500_000_000})[0] is Outcome.PASS
    assert one(bundle, {"PROPOSED_AMOUNT": 500_000_001})[0] is Outcome.FAIL
    assert one(bundle, {"PROPOSED_AMOUNT": 499_999_999})[0] is Outcome.PASS


def test_t_pol_03_between_is_inclusive(load: Loader) -> None:
    bundle = load(rule_yaml("POL-X-001", "DSCR", "BETWEEN", '["0.9", "1.1"]'))
    for ok in ("0.9", "1.0", "1.1"):
        assert one(bundle, {"DSCR": Decimal(ok)})[0] is Outcome.PASS
    for bad in ("0.89", "1.11"):
        assert one(bundle, {"DSCR": Decimal(bad)})[0] is Outcome.FAIL


def test_t_pol_04_bool_operators(load: Loader) -> None:
    true_rule = load(rule_yaml("POL-X-001", "KYC_MATCH", "IS_TRUE"))
    assert one(true_rule, {"KYC_MATCH": True})[0] is Outcome.PASS
    assert one(true_rule, {"KYC_MATCH": False})[0] is Outcome.FAIL
    false_rule = load(rule_yaml("POL-X-001", "KYC_MATCH", "IS_FALSE"))
    assert one(false_rule, {"KYC_MATCH": False})[0] is Outcome.PASS
    assert one(false_rule, {"KYC_MATCH": True})[0] is Outcome.FAIL


def test_t_pol_05_enum_operators(load: Loader) -> None:
    not_in = load(rule_yaml("POL-X-001", "SECTOR_CODE", "NOT_IN", "[ARMS, CRYPTO]"))
    assert one(not_in, {"SECTOR_CODE": "TEXTILES"})[0] is Outcome.PASS
    assert one(not_in, {"SECTOR_CODE": "ARMS"})[0] is Outcome.FAIL
    in_rule = load(rule_yaml("POL-X-001", "SECTOR_CODE", "IN", "[TEXTILES, FOOD]"))
    assert one(in_rule, {"SECTOR_CODE": "FOOD"})[0] is Outcome.PASS
    assert one(in_rule, {"SECTOR_CODE": "ARMS"})[0] is Outcome.FAIL
    eq_rule = load(rule_yaml("POL-X-001", "SECTOR_CODE", "EQ", "TEXTILES"))
    assert one(eq_rule, {"SECTOR_CODE": "TEXTILES"})[0] is Outcome.PASS
    assert one(eq_rule, {"SECTOR_CODE": "FOOD"})[0] is Outcome.FAIL


@pytest.mark.parametrize("missing", [None, "absent"])
def test_t_pol_06_unknown_fact_on_hard_rule_blocks(load: Loader, missing: str | None) -> None:
    bundle = load(rule_yaml("POL-X-001", "DSCR", "GTE", '"1.25"'))
    facts: dict[str, object] = {} if missing == "absent" else {"DSCR": None}
    (result,) = evaluate(bundle, facts)
    assert result.outcome is Outcome.UNKNOWN
    assert result.reason_code is ReasonCode.UNKNOWN_FACT
    assert blocking([result]) == [result]


@pytest.mark.parametrize(
    ("fact", "op", "thr", "bad_value"),
    [
        ("PROPOSED_AMOUNT", "LTE", "1000", 1.5),  # float
        ("PROPOSED_AMOUNT", "LTE", "1000", True),  # bool is not a number
        ("PROPOSED_AMOUNT", "LTE", "1000", "999"),  # str
        ("PROPOSED_AMOUNT", "LTE", "1000", Decimal("5")),  # Decimal for a paise fact
        ("BOUNCE_COUNT", "LTE", "3", -1),  # negative count
        ("DSCR", "GTE", '"1.25"', 1.3),  # float for a ratio
        ("DSCR", "GTE", '"1.25"', 2),  # int for a ratio
        ("DSCR", "GTE", '"1.25"', Decimal("NaN")),
        ("DSCR", "GTE", '"1.25"', Decimal("Infinity")),
        ("KYC_MATCH", "IS_TRUE", None, 1),  # int is not bool
        ("KYC_MATCH", "IS_TRUE", None, "true"),
        ("SECTOR_CODE", "NOT_IN", "[ARMS]", "arms"),  # lower-case spelling must not slip through
        ("SECTOR_CODE", "NOT_IN", "[ARMS]", "ARMS "),
        ("SECTOR_CODE", "NOT_IN", "[ARMS]", 7),
        ("SECTOR_CODE", "NOT_IN", "[ARMS]", ["ARMS"]),
    ],
)
def test_t_pol_07_wrong_type_is_unknown_type_never_pass(
    load: Loader, fact: str, op: str, thr: str | None, bad_value: object
) -> None:
    bundle = load(rule_yaml("POL-X-001", fact, op, thr))
    (result,) = evaluate(bundle, {fact: bad_value})
    assert result.outcome is Outcome.UNKNOWN
    assert result.reason_code is ReasonCode.UNKNOWN_TYPE
    assert blocking([result]) == [result]


def test_t_pol_08_soft_on_unknown_follows_setting(load: Loader) -> None:
    warn = load(
        rule_yaml("POL-X-001", "BUREAU_SCORE", "GTE", "650", kind="SOFT", on_unknown="WARN")
    )
    (w,) = evaluate(warn, {})
    assert (w.outcome, w.reason_code) == (Outcome.UNKNOWN, ReasonCode.UNKNOWN_FACT)
    assert blocking([w]) == []
    fail = load(
        rule_yaml("POL-X-001", "BUREAU_SCORE", "GTE", "650", kind="SOFT", on_unknown="FAIL")
    )
    (f,) = evaluate(fail, {})
    assert (f.outcome, f.reason_code) == (Outcome.FAIL, ReasonCode.UNKNOWN_FACT)
    assert blocking([f]) == []  # SOFT never blocks


def test_t_pol_09_soft_failure_is_not_blocking(load: Loader) -> None:
    bundle = load(
        rule_yaml("POL-X-001", "BUREAU_SCORE", "GTE", "650", kind="SOFT", on_unknown="WARN")
    )
    (result,) = evaluate(bundle, {"BUREAU_SCORE": 500})
    assert result.outcome is Outcome.FAIL
    assert blocking([result]) == []


def test_t_pol_10_stricter_wins_with_two_rules_on_one_fact(load: Loader) -> None:
    bundle = load(
        rule_yaml("POL-A-001", "DSCR", "GTE", '"1.25"'),
        rule_yaml("POL-A-002", "DSCR", "GTE", '"1.50"'),
    )
    results = evaluate(bundle, {"DSCR": Decimal("1.30")})
    assert [r.outcome for r in results] == [Outcome.PASS, Outcome.FAIL]
    assert [r.rule_id for r in blocking(results)] == ["POL-A-002"]


def test_t_pol_11_results_sorted_by_rule_id_and_deterministic(load: Loader) -> None:
    bundle = load(
        rule_yaml("POL-Z-001", "KYC_MATCH", "IS_TRUE"),
        rule_yaml("POL-A-001", "UDYAM_VALID", "IS_TRUE"),
        rule_yaml("POL-M-001", "BOUNCE_COUNT", "LTE", "3"),
    )
    facts = {"KYC_MATCH": True, "UDYAM_VALID": False, "BOUNCE_COUNT": 2}
    first = evaluate(bundle, facts)
    assert [r.rule_id for r in first] == ["POL-A-001", "POL-M-001", "POL-Z-001"]
    assert evaluate(bundle, facts) == first


def test_t_pol_12_evidence_ids_flow_through_sorted(load: Loader) -> None:
    bundle = load(rule_yaml("POL-X-001", "DSCR", "GTE", '"1.25"'))
    ev = {"DSCR": ["ev:B:F:p001:r002", "ev:A:F:p001:r001", "ev:B:F:p001:r002"]}
    (result,) = evaluate(bundle, {"DSCR": Decimal("2")}, ev)
    assert result.input_ev_ids == ("ev:A:F:p001:r001", "ev:B:F:p001:r002")


def test_t_pol_13_result_text_fields(load: Loader) -> None:
    bundle = load(rule_yaml("POL-X-001", "DSCR", "GTE", '"1.25"', clause="POL-5.1"))
    (result,) = evaluate(bundle, {"DSCR": Decimal("1.1")})
    assert result.observed_value_text == "1.1"
    assert result.threshold_text == "GTE 1.25"
    assert result.clause_ref == "POL-5.1"


def test_t_pol_14_stage_filter(load: Loader) -> None:
    bundle = load(
        rule_yaml("POL-A-001", "PROPOSED_AMOUNT", "LTE", "100", stage="PROPOSAL"),
        rule_yaml("POL-B-001", "KYC_MATCH", "IS_TRUE"),
    )
    pre = evaluate(bundle, {}, stage=PolicyStage.PRE_STRUCTURING)
    assert [r.rule_id for r in pre] == ["POL-B-001"]
    proposal = evaluate(bundle, {"PROPOSED_AMOUNT": 50}, stage=PolicyStage.PROPOSAL)
    assert [r.rule_id for r in proposal] == ["POL-A-001"]
    assert len(evaluate(bundle, {})) == 2


def test_t_pol_15_extra_facts_are_ignored(load: Loader) -> None:
    bundle = load(rule_yaml("POL-X-001", "KYC_MATCH", "IS_TRUE"))
    assert one(bundle, {"KYC_MATCH": True, "NOT_A_FACT": object()})[0] is Outcome.PASS


def test_t_pol_16_blocking_only_hard_fail_or_unknown(load: Loader) -> None:
    bundle = load(
        rule_yaml("POL-A-001", "KYC_MATCH", "IS_TRUE"),
        rule_yaml("POL-B-001", "UDYAM_VALID", "IS_TRUE"),
        rule_yaml("POL-C-001", "BOUNCE_COUNT", "LTE", "3"),
        rule_yaml("POL-D-001", "BUREAU_SCORE", "GTE", "650", kind="SOFT", on_unknown="FAIL"),
    )
    results = evaluate(bundle, {"KYC_MATCH": False, "UDYAM_VALID": True})
    assert [r.rule_id for r in blocking(results)] == ["POL-A-001", "POL-C-001"]
    assert blocking([]) == []
