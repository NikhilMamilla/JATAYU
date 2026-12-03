"""T-POL-20..: the loader rejects every kind of bad policy with an E-POL code."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tests.policy.policy_builders import TAIL, policy_text, rule_yaml

from saakshya.kernel.policy import (
    PolicyBundle,
    PolicyInvalid,
    load_policy_from_bytes,
    load_policy_from_text,
)
from saakshya.kernel.policy.loader import MAX_POLICY_BYTES
from saakshya.kernel.policy.validate import MAX_RULES

pytestmark = pytest.mark.unit
GOOD = rule_yaml("POL-A-001", "KYC_MATCH", "IS_TRUE")


def reject(text: str, code: str) -> None:
    with pytest.raises(PolicyInvalid) as info:
        load_policy_from_text(text)
    assert info.value.code == code, info.value.message


def test_t_pol_20_valid_minimal_policy_loads() -> None:
    bundle = load_policy_from_text(policy_text(GOOD))
    assert isinstance(bundle, PolicyBundle)
    assert bundle.rules[0].rule_id == "POL-A-001"
    assert len(bundle.policy_hash) == 64


@pytest.mark.parametrize("text", ["", "   \n\t", "# only a comment\n"])
def test_t_pol_21_empty_file(text: str) -> None:
    reject(text, "E-POL-001")


def test_t_pol_22_not_utf8_bytes() -> None:
    with pytest.raises(PolicyInvalid) as info:
        load_policy_from_bytes(b"\xff\xfe\x00bad")
    assert info.value.code == "E-POL-001"


def test_t_pol_23_nul_byte() -> None:
    reject(policy_text(GOOD) + "\x00", "E-POL-001")


def test_t_pol_24_oversized_file() -> None:
    padding = "# " + "x" * 200 + "\n"
    text = padding * (MAX_POLICY_BYTES // len(padding) + 5) + policy_text(GOOD)
    reject(text, "E-POL-007")
    with pytest.raises(PolicyInvalid) as info:
        load_policy_from_bytes(b"#" * (MAX_POLICY_BYTES + 1))
    assert info.value.code == "E-POL-007"


def test_t_pol_25_too_many_rules() -> None:
    rules = [rule_yaml(f"POL-R{i:04d}", "KYC_MATCH", "IS_TRUE") for i in range(MAX_RULES + 1)]
    reject(policy_text(*rules), "E-POL-007")


def test_t_pol_26_duplicate_rule_id() -> None:
    reject(policy_text(GOOD, rule_yaml("POL-A-001", "UDYAM_VALID", "IS_TRUE")), "E-POL-002")


def test_t_pol_27_duplicate_yaml_key() -> None:
    text = policy_text(GOOD).replace("version: 1\nrules:", "version: 1\nversion: 2\nrules:", 1)
    reject(text, "E-POL-001")


def test_t_pol_28_unknown_top_level_key() -> None:
    reject(policy_text(GOOD, tail=TAIL + "surprise: 1\n"), "E-POL-001")


def test_t_pol_29_unknown_rule_key() -> None:
    reject(
        policy_text(rule_yaml("POL-A-001", "KYC_MATCH", "IS_TRUE", extra="    bonus: 1")),
        "E-POL-001",
    )


@pytest.mark.parametrize(
    "bad",
    ["&anchor", "!!python/object/apply:os.system [x]", "!!binary abc", "!custom x"],
)
def test_t_pol_30_yaml_tags_and_anchors_rejected(bad: str) -> None:
    reject(
        policy_text(GOOD).replace("synthetic: true", f"synthetic: {bad}\nextra: true"), "E-POL-001"
    )
    reject(policy_text(GOOD).replace("TEST-POLICY", f"TEST-POLICY\nx: {bad}"), "E-POL-001")


def test_t_pol_31_alias_rejected() -> None:
    text = policy_text(GOOD).replace(
        "version: 1\nrules:", "version: 1\nextra: &p {}\nother: *p\nrules:"
    )
    reject(text, "E-POL-001")


def test_t_pol_32_float_anywhere_rejected() -> None:
    reject(policy_text(rule_yaml("POL-A-001", "DSCR", "GTE", "1.25")), "E-POL-001")
    reject(policy_text(GOOD, tail=TAIL.replace("A: 1100", "A: 11.5")), "E-POL-001")
    reject(policy_text(rule_yaml("POL-A-001", "DSCR", "GTE", ".inf")), "E-POL-001")


def test_t_pol_33_date_rejected() -> None:
    reject(policy_text(GOOD).replace("TEST-POLICY", "2026-12-01"), "E-POL-001")


def test_t_pol_34_top_level_not_a_mapping() -> None:
    reject("- a\n- b\n", "E-POL-001")
    reject("just text", "E-POL-001")


def test_t_pol_35_malformed_yaml() -> None:
    reject("synthetic: true\nrules: [unclosed", "E-POL-001")


def test_t_pol_36_missing_clause_ref_or_rationale() -> None:
    no_clause = GOOD.replace("    clause_ref: POL-1.1\n", "")
    reject(policy_text(no_clause), "E-POL-001")
    no_rationale = GOOD.replace("    rationale: test rationale", "")
    reject(policy_text(no_rationale), "E-POL-001")
    reject(policy_text(GOOD.replace("POL-1.1", "clause one")), "E-POL-008")
    reject(policy_text(GOOD.replace("test rationale", '"  "')), "E-POL-008")


def test_t_pol_37_hard_rule_must_fail_on_unknown() -> None:
    reject(
        policy_text(rule_yaml("POL-A-001", "KYC_MATCH", "IS_TRUE", on_unknown="WARN")), "E-POL-006"
    )


def test_t_pol_38_soft_rule_may_warn() -> None:
    text = policy_text(
        rule_yaml("POL-A-001", "BUREAU_SCORE", "GTE", "650", kind="SOFT", on_unknown="WARN")
    )
    assert load_policy_from_text(text).rules[0].on_unknown == "WARN"


def test_t_pol_39_unknown_fact_code() -> None:
    reject(policy_text(rule_yaml("POL-A-001", "MADE_UP_FACT", "GTE", "1")), "E-POL-003")


@pytest.mark.parametrize(
    ("fact", "op", "thr"),
    [
        ("KYC_MATCH", "LTE", "1"),  # numeric op on bool
        ("DSCR", "IS_TRUE", None),  # bool op on ratio
        ("SECTOR_CODE", "GTE", "ARMS"),  # numeric op on enum
        ("PROPOSED_AMOUNT", "IN", "[1, 2]"),  # IN on a number
        ("PROPOSED_AMOUNT", "LTE", '"100"'),  # string for paise
        ("PROPOSED_AMOUNT", "LTE", "true"),  # bool for paise
        ("PROPOSED_AMOUNT", "LTE", "[1]"),  # list for scalar
        ("PROPOSED_AMOUNT", "LTE", None),  # missing threshold
        ("DSCR", "GTE", "abc"),  # not a number
        ("DSCR", "GTE", '"1.2.3"'),
        ("BOUNCE_COUNT", "LTE", "-1"),  # negative count
        ("SECTOR_CODE", "NOT_IN", "[arms]"),  # lower-case enum
        ("SECTOR_CODE", "NOT_IN", "[]"),  # empty list
        ("SECTOR_CODE", "NOT_IN", "[ARMS, ARMS]"),  # duplicates
        ("SECTOR_CODE", "NOT_IN", "ARMS"),  # scalar for list op
        ("PROPOSED_AMOUNT", "BETWEEN", "[1]"),  # wrong arity
        ("PROPOSED_AMOUNT", "BETWEEN", "[1, 2, 3]"),
        ("KYC_MATCH", "IS_TRUE", "true"),  # bool op with threshold
    ],
)
def test_t_pol_40_type_and_operator_mismatch(fact: str, op: str, thr: str | None) -> None:
    reject(policy_text(rule_yaml("POL-A-001", fact, op, thr)), "E-POL-005")


def test_t_pol_41_between_low_greater_than_high() -> None:
    reject(
        policy_text(rule_yaml("POL-A-001", "PROPOSED_AMOUNT", "BETWEEN", "[10, 5]")), "E-POL-004"
    )


@pytest.mark.parametrize(
    "pair",
    [
        (("DSCR", "GTE", '"2"'), ("DSCR", "LTE", '"1"')),
        (("PROPOSED_AMOUNT", "GT", "10"), ("PROPOSED_AMOUNT", "LT", "10")),
        (("PROPOSED_AMOUNT", "GT", "10"), ("PROPOSED_AMOUNT", "LT", "11")),  # no integer between
        (("DSCR", "GT", '"1"'), ("DSCR", "LT", '"1"')),
        (("DSCR", "GT", '"1"'), ("DSCR", "LTE", '"1"')),
        (("PROPOSED_AMOUNT", "EQ", "5"), ("PROPOSED_AMOUNT", "GT", "5")),
        (("PROPOSED_AMOUNT", "BETWEEN", "[1, 5]"), ("PROPOSED_AMOUNT", "GTE", "6")),
        (("KYC_MATCH", "IS_TRUE", None), ("KYC_MATCH", "IS_FALSE", None)),
        (("SECTOR_CODE", "EQ", "ARMS"), ("SECTOR_CODE", "NOT_IN", "[ARMS]")),
        (("SECTOR_CODE", "IN", "[ARMS, FOOD]"), ("SECTOR_CODE", "IN", "[TEXTILES]")),
    ],
)
def test_t_pol_42_contradictory_rules_rejected(
    pair: tuple[tuple[str, str, str | None], ...],
) -> None:
    (f1, o1, t1), (f2, o2, t2) = pair
    reject(
        policy_text(rule_yaml("POL-A-001", f1, o1, t1), rule_yaml("POL-B-001", f2, o2, t2)),
        "E-POL-004",
    )


@pytest.mark.parametrize(
    "pair",
    [
        (("DSCR", "GTE", '"1.25"'), ("DSCR", "GTE", '"1.5"')),  # same direction: stricter wins
        (("DSCR", "GTE", '"1"'), ("DSCR", "LTE", '"1"')),  # touch at one point, both inclusive
        (("PROPOSED_AMOUNT", "GT", "10"), ("PROPOSED_AMOUNT", "LT", "12")),  # 11 fits
        (("SECTOR_CODE", "IN", "[ARMS, FOOD]"), ("SECTOR_CODE", "NOT_IN", "[ARMS]")),
        (("KYC_MATCH", "IS_TRUE", None), ("UDYAM_VALID", "IS_FALSE", None)),  # different facts
    ],
)
def test_t_pol_43_compatible_rules_accepted(pair: tuple[tuple[str, str, str | None], ...]) -> None:
    (f1, o1, t1), (f2, o2, t2) = pair
    load_policy_from_text(
        policy_text(rule_yaml("POL-A-001", f1, o1, t1), rule_yaml("POL-B-001", f2, o2, t2))
    )


@pytest.mark.parametrize(
    "bad_tail",
    [
        TAIL.replace("E: 2200", "E: 50"),  # rate too low
        TAIL.replace("E: 2200", "E: 99999"),
        TAIL.replace(
            "pricing: {A: 1100, B: 1300, C: 1500, D: 1800, E: 2200}", "pricing: {A: 1100}"
        ),
        TAIL.replace("min_ticket_paise: 10000000", "min_ticket_paise: 0"),
        TAIL.replace("min_ticket_paise: 10000000", "min_ticket_paise: 10500000"),  # not a multiple
        TAIL.replace("max_scenarios: 3", "max_scenarios: 4"),
        TAIL.replace("[12, 24, 36]", "[]"),
        TAIL.replace("[12, 24, 36]", "[24, 12]"),
        TAIL.replace("[12, 24, 36]", "[12, 12]"),
        TAIL.replace("[12, 24, 36]", "[0, 12]"),
        TAIL.replace("[12, 24, 36]", "[12, 999]"),
    ],
)
def test_t_pol_44_bad_pricing_or_structuring(bad_tail: str) -> None:
    reject(policy_text(GOOD, tail=bad_tail), "E-POL-008")


def test_t_pol_45_missing_pricing_or_structuring_section() -> None:
    reject(policy_text(GOOD, tail=""), "E-POL-001")


def test_t_pol_46_no_rules_and_bad_ids() -> None:
    reject(policy_text(tail=TAIL).replace("rules:\n", "rules: []\n"), "E-POL-008")
    reject(policy_text(rule_yaml("pol-a-001", "KYC_MATCH", "IS_TRUE")), "E-POL-008")
    reject(policy_text(GOOD).replace("policy_id: TEST-POLICY", "policy_id: x"), "E-POL-008")
    reject(policy_text(GOOD).replace("version: 1\nrules:", "version: 0\nrules:"), "E-POL-008")


def test_t_pol_47_parameters_section_no_longer_exists() -> None:
    """Policy never restates detector tolerances (decision A2), so there is no `parameters`."""
    reject(policy_text(GOOD).replace("rules:", "parameters: {}\nrules:", 1), "E-POL-001")
    reject(
        policy_text(rule_yaml("POL-A-001", "KYC_MATCH", "IS_TRUE", extra="    tolerance_param: x")),
        "E-POL-001",
    )


def test_t_pol_48_load_from_bytes_roundtrip() -> None:
    text = policy_text(GOOD)
    assert load_policy_from_bytes(text.encode()) == load_policy_from_text(text)


def test_t_pol_49_loader_error_does_not_echo_file_values() -> None:
    secret = "TOP SECRET VALUE!"
    with pytest.raises(PolicyInvalid) as info:
        load_policy_from_text(
            policy_text(GOOD).replace("policy_id: TEST-POLICY", f"policy_id: {secret}")
        )
    assert secret not in str(info.value)


def test_t_pol_50_error_codes_not_retryable() -> None:
    from saakshya.kernel.policy.errors import ERROR_RETRYABLE

    assert ERROR_RETRYABLE
    assert not any(ERROR_RETRYABLE.values())


def test_t_pol_51_load_fixture_factory(load: Callable[..., PolicyBundle]) -> None:
    assert load(GOOD).policy_id == "TEST-POLICY"
