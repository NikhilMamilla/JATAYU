"""T-POL-80..: the sector map (NIC prefix to sector code) for POL-SEC-001."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from tests.policy.policy_builders import TAIL, policy_text, rule_yaml

from saakshya.kernel.policy import PolicyInvalid, load_policy_from_text
from saakshya.kernel.policy.sector import sector_for_nic

pytestmark = pytest.mark.unit

SEC = rule_yaml("POL-SEC-001", "SECTOR_CODE", "NOT_IN", "[ARMS, GAMBLING]")
MAP = {"10": "MANUFACTURING", "25": "MANUFACTURING", "2520": "ARMS", "92": "GAMBLING"}


def map_yaml(entries: dict[str, str], extra: str = "") -> str:
    lines = ["sector_map:"] + [f'  "{k}": {v}' for k, v in entries.items()]
    return TAIL + "\n".join(lines) + "\n" + extra


def load(entries: dict[str, str], *, extra: str = "", rule: str = SEC) -> object:
    return load_policy_from_text(policy_text(rule, tail=map_yaml(entries, extra)))


def refused(entries: dict[str, str], *, extra: str = "", rule: str = SEC) -> PolicyInvalid:
    with pytest.raises(PolicyInvalid) as info:
        load(entries, extra=extra, rule=rule)
    return info.value


# ---- lookup -----------------------------------------------------------------------------------


def test_t_pol_80_longest_prefix_wins() -> None:
    assert sector_for_nic(MAP, "25201") == "ARMS"  # sub-class under class 2520
    assert sector_for_nic(MAP, "2520") == "ARMS"
    assert sector_for_nic(MAP, "25110") == "MANUFACTURING"  # falls back to the division
    assert sector_for_nic(MAP, "92009") == "GAMBLING"
    assert sector_for_nic(MAP, "10") == "MANUFACTURING"


@pytest.mark.parametrize(
    "code",
    [
        None,
        "",
        " ",
        "1",
        "99",
        "26",
        "abc",
        "25-20",
        "2\uff1520",
        "\u0661\u0660\u0662\u0660",
        "1234567",
        "25 20",
        "-25",
    ],
)
def test_t_pol_81_a_miss_or_a_strange_code_gives_no_sector(code: str | None) -> None:
    assert sector_for_nic(MAP, code) is None


def test_t_pol_82_surrounding_spaces_are_ignored_but_inner_ones_are_not() -> None:
    assert sector_for_nic(MAP, " 25201 ") == "ARMS"
    assert sector_for_nic(MAP, "25 201") is None


@given(st.text(max_size=12))
def test_t_pol_83_the_lookup_never_raises(code: str) -> None:
    result = sector_for_nic(MAP, code)
    assert result is None or result in set(MAP.values())


# ---- validator --------------------------------------------------------------------------------


def test_t_pol_84_a_valid_map_loads_into_the_bundle() -> None:
    bundle = load(MAP)
    assert bundle.sector_map == MAP  # type: ignore[attr-defined]


@pytest.mark.parametrize("key", ["1", "123456", "ab", "2.5", "\uff12\uff15", "-2", "2 5", ""])
def test_t_pol_85_bad_keys_are_refused(key: str) -> None:
    err = refused({**MAP, key: "MANUFACTURING"})
    assert err.code in {"E-POL-001", "E-POL-008"}


def test_t_pol_86_an_unquoted_integer_key_is_refused() -> None:
    text = policy_text(SEC, tail=TAIL + "sector_map:\n  25: MANUFACTURING\n  2520: ARMS\n")
    with pytest.raises(PolicyInvalid):
        load_policy_from_text(text)


@pytest.mark.parametrize("value", ["manufacturing", "A-B", "", "X" * 65, "HAS SPACE"])
def test_t_pol_87_bad_values_are_refused(value: str) -> None:
    with pytest.raises(PolicyInvalid):
        load_policy_from_text(
            policy_text(SEC, tail=TAIL + f'sector_map:\n  "10": "{value}"\n  "2520": ARMS\n')
        )


def test_t_pol_88_a_blocked_code_missing_from_the_map_is_refused() -> None:
    err = refused({"10": "MANUFACTURING", "92": "GAMBLING"})  # ARMS never appears
    assert err.code == "E-POL-008"
    assert "ARMS" in err.message


def test_t_pol_89_an_empty_or_missing_map_is_refused_when_a_rule_reads_sector_code() -> None:
    assert refused({}).code == "E-POL-001"  # "sector_map:" with no entries is YAML null
    with pytest.raises(PolicyInvalid) as info:
        load_policy_from_text(policy_text(SEC, tail=TAIL + "sector_map: {}\n"))
    assert info.value.code == "E-POL-008"
    with pytest.raises(PolicyInvalid):
        load_policy_from_text(policy_text(SEC, sectors=False))  # no sector_map key


def test_t_pol_90_a_policy_without_a_sector_rule_needs_no_map() -> None:
    bundle = load_policy_from_text(policy_text(rule_yaml("POL-A-001", "DSCR", "GTE", '"1.25"')))
    assert bundle.sector_map == {}


def test_t_pol_91_too_many_entries_are_refused() -> None:
    many = {f"{n:04d}": "MANUFACTURING" for n in range(1000, 1600)}
    many["2520"] = "ARMS"
    many["92"] = "GAMBLING"
    assert refused(many).code == "E-POL-007"


def test_t_pol_92_a_code_without_nic_is_accepted_only_when_listed() -> None:
    rule = rule_yaml("POL-SEC-001", "SECTOR_CODE", "NOT_IN", "[ARMS, CRYPTO]")
    assert refused({"10": "MANUFACTURING", "2520": "ARMS"}, rule=rule).code == "E-POL-008"
    bundle = load(
        {"10": "MANUFACTURING", "2520": "ARMS"},
        extra="sector_codes_without_nic: [CRYPTO]\n",
        rule=rule,
    )
    assert bundle.sector_codes_without_nic == ("CRYPTO",)  # type: ignore[attr-defined]


def test_t_pol_93_a_code_cannot_be_both_mapped_and_listed_without_nic() -> None:
    err = refused(MAP, extra="sector_codes_without_nic: [ARMS]\n")
    assert err.code == "E-POL-008"


def test_t_pol_94_a_listed_code_must_be_well_formed_and_unique() -> None:
    for bad in ("[crypto]", "[CRYPTO, CRYPTO]", '[""]'):
        with pytest.raises(PolicyInvalid):
            load(MAP, extra=f"sector_codes_without_nic: {bad}\n")


# ---- hash -------------------------------------------------------------------------------------


def test_t_pol_95_the_map_is_covered_by_the_hash() -> None:
    base = load(MAP).policy_hash  # type: ignore[attr-defined]
    changed = load({**MAP, "10": "OTHER"}).policy_hash  # type: ignore[attr-defined]
    added = load({**MAP, "11": "MANUFACTURING"}).policy_hash  # type: ignore[attr-defined]
    reordered = load(dict(reversed(list(MAP.items())))).policy_hash  # type: ignore[attr-defined]
    assert len({base, changed, added}) == 3
    assert reordered == base
