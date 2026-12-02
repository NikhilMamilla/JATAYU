"""T-KYC tests: PAN / GSTIN / Udyam structure checks and name comparison. All identifiers are SYNTHETIC."""
# ruff: noqa: RUF001 - look-alike Unicode characters (Cyrillic, fullwidth, Arabic-Indic) are the point of these tests

from __future__ import annotations

import pytest

from saakshya.agents.credit_risk.identity import (
    PAN_HOLDER_TYPES,
    check_gstin,
    check_pan,
    check_udyam,
    compare_names,
    normalise_name,
)


# ---------------------------------------------------------------- PAN
@pytest.mark.parametrize("holder", sorted(PAN_HOLDER_TYPES))
def test_t_kyc_01_valid_pan_for_every_holder_type(holder: str) -> None:
    result = check_pan(f"ABC{holder}K1234F")
    assert (result.valid, result.reason, result.detail) == (True, "OK", PAN_HOLDER_TYPES[holder])


@pytest.mark.parametrize(
    ("text", "canonical"), [("abcpk1234f", "ABCPK1234F"), ("  ABCPK1234F\n", "ABCPK1234F")]
)
def test_t_kyc_02_lowercase_and_surrounding_whitespace_are_canonicalised(
    text: str, canonical: str
) -> None:
    assert check_pan(text).canonical == canonical
    assert check_pan(text).valid


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "EMPTY"),
        ("   ", "EMPTY"),
        ("ABCPK1234", "BAD_LENGTH"),  # truncated
        ("ABCPK1234FF", "BAD_LENGTH"),
        ("ABCPK 1234", "BAD_PATTERN"),  # internal space
        ("ABCP11234F", "BAD_PATTERN"),
        ("ABCPK12345", "BAD_PATTERN"),
        ("1BCPK1234F", "BAD_PATTERN"),
        ("ABCXK1234F", "UNKNOWN_HOLDER_TYPE"),
        ("ABCPK1234Ф", "NON_ASCII"),  # Cyrillic EF at the end
        ("АBCPK1234F", "NON_ASCII"),  # Cyrillic A look-alike
        ("ＡＢＣＰＫ１２３４Ｆ", "NON_ASCII"),  # fullwidth: not silently repaired
    ],
)
def test_t_kyc_03_invalid_pan(text: str, reason: str) -> None:
    result = check_pan(text)
    assert not result.valid
    assert result.reason == reason


# ---------------------------------------------------------------- GSTIN (structure only, no checksum)
SYNTH_PAN = "ABCPK1234F"


def test_t_kyc_10_valid_gstin_structure_and_embedded_pan() -> None:
    result = check_gstin(f"29{SYNTH_PAN}1ZQ", applicant_pan=SYNTH_PAN)
    assert (result.valid, result.reason, result.detail) == (True, "OK", "29")


def test_t_kyc_11_check_character_is_deliberately_not_validated() -> None:
    # Synthetic GSTINs are invented to FAIL the real checksum; every check character must pass the structure check.
    for check in "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ":
        assert check_gstin(f"07{SYNTH_PAN}2Z{check}").valid


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (f"00{SYNTH_PAN}1ZQ", "UNKNOWN_STATE_CODE"),
        (f"39{SYNTH_PAN}1ZQ", "UNKNOWN_STATE_CODE"),
        (f"99{SYNTH_PAN}1ZQ", "UNKNOWN_STATE_CODE"),
        (f"29{SYNTH_PAN}0ZQ", "BAD_PATTERN"),  # entity number 0 does not exist
        (f"29{SYNTH_PAN}1YQ", "BAD_PATTERN"),  # 14th character must be Z
        (f"29{SYNTH_PAN}1Z", "BAD_LENGTH"),
        ("29ABCXK1234F1ZQ", "EMBEDDED_PAN_INVALID"),
        (f"2 9{SYNTH_PAN}1Z", "BAD_PATTERN"),
        (f"29{SYNTH_PAN}1ZЗ", "NON_ASCII"),
    ],
)
def test_t_kyc_12_invalid_gstin(text: str, reason: str) -> None:
    assert check_gstin(text).reason == reason


def test_t_kyc_13_state_97_other_territory_is_accepted() -> None:
    assert check_gstin(f"97{SYNTH_PAN}1ZQ").valid


@pytest.mark.parametrize("applicant", ["ABCPK1234G", "ZZZPK1234F", "not-a-pan"])
def test_t_kyc_14_embedded_pan_must_equal_applicant_pan(applicant: str) -> None:
    assert (
        check_gstin(f"29{SYNTH_PAN}1ZQ", applicant_pan=applicant).reason == "EMBEDDED_PAN_MISMATCH"
    )


def test_t_kyc_15_lowercase_gstin_and_applicant_pan_compare_canonically() -> None:
    assert check_gstin(f"29{SYNTH_PAN.lower()}1zq", applicant_pan=f" {SYNTH_PAN.lower()} ").valid


# ---------------------------------------------------------------- Udyam
def test_t_kyc_20_valid_udyam() -> None:
    result = check_udyam("UDYAM-KA-03-0012345")
    assert (result.valid, result.detail) == (True, "KA")
    assert check_udyam("udyam-ka-03-0012345").canonical == "UDYAM-KA-03-0012345"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("UDYAM-KA-03-001234", "BAD_LENGTH"),  # truncated
        ("UDYAMKA030012345", "BAD_LENGTH"),
        ("UDYAM-KA-3-00123456", "BAD_PATTERN"),
        ("UDYAM-K1-03-0012345", "BAD_PATTERN"),
        ("UDYAM-KA-03-00123A5", "BAD_PATTERN"),
        ("UDYOG-KA-03-0012345", "BAD_PATTERN"),
        ("UDYAM-I-KA-00123456", "BAD_PATTERN"),  # 19 chars; Udyam Assist numbers are out of scope
        ("UDYAM-KA-03-00123٤" + "5", "NON_ASCII"),  # Arabic-Indic digit four
        ("", "EMPTY"),
    ],
)
def test_t_kyc_21_invalid_udyam(text: str, reason: str) -> None:
    assert check_udyam(text).reason == reason


# ---------------------------------------------------------------- names
@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Ramesh Kumar", "RAMESH KUMAR"),
        ("Mr. Ramesh Kumar", "Shri Ramesh Kumar"),
        ("Kumar, Ramesh", "Ramesh Kumar"),  # order differs
        ("M/s Shree Ganesh Traders Pvt. Ltd.", "SHREE GANESH TRADERS PRIVATE LIMITED"),
        ("Shree Ganesh Traders", "Shree Ganesh Traders Pvt Ltd"),  # legal form on one side only
        ("Sai Krishna Stores", "Saikrishna Stores"),  # spacing
        ("RAMESH  KUMAR", "ramesh-kumar"),
    ],
)
def test_t_kyc_30_matching_variants(left: str, right: str) -> None:
    assert compare_names(left, right).outcome == "MATCH"


@pytest.mark.parametrize(
    ("left", "right", "reason"),
    [
        ("R. Kumar", "Ramesh Kumar", "INITIALS"),
        ("R K Sharma", "Rajesh Kumar Sharma", "INITIALS"),
        (
            "Ramesh Kumar",
            "Rajesh Kumar",
            "SPELLING",
        ),  # false friend: different people, one letter apart
        ("Suresh Kumar", "Sureshh Kumar", "SPELLING"),
        ("Ramesh Kumar Verma", "Ramesh Verma", "EXTRA_WORD"),
        (
            "Shree Ganesh Traders LLP",
            "Shree Ganesh Traders Pvt Ltd",
            "LEGAL_FORM_DIFFERS",
        ),  # false friend
    ],
)
def test_t_kyc_31_possible_variants_need_an_officer(left: str, right: str, reason: str) -> None:
    assert compare_names(left, right) == compare_names(right, left)
    result = compare_names(left, right)
    assert (result.outcome, result.reason) == ("POSSIBLE", reason)


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("Ramesh Kumar", "Suresh Patel"),
        ("A. Kumar", "Kumar Traders"),
        (
            "Ram Lal",
            "Ravi Lal",
        ),  # short names: one letter apart is still too risky to call POSSIBLE
        ("Shree Ganesh Traders", "Shree Lakshmi Traders"),
        ("Ramesh", "Ramesh Kumar Verma"),
    ],
)
def test_t_kyc_32_mismatches(left: str, right: str) -> None:
    assert compare_names(left, right).outcome == "MISMATCH"


def test_t_kyc_33_same_initials_different_people_are_never_a_match() -> None:
    assert compare_names("A. Sharma", "Anil Sharma").outcome == "POSSIBLE"
    assert compare_names("A. Sharma", "Arun Sharma").outcome == "POSSIBLE"
    assert compare_names("Anil Sharma", "Arun Sharma").outcome == "MISMATCH"


@pytest.mark.parametrize("text", ["", "   ", "Mr.", "M/s", "!!!"])
def test_t_kyc_34_unusable_name_raises_instead_of_matching(text: str) -> None:
    with pytest.raises(ValueError):
        normalise_name(text)


def test_t_kyc_35_normalisation() -> None:
    assert normalise_name("M/s. Shree   Ganesh Traders (P) Ltd.").tokens == (
        "SHREE",
        "GANESH",
        "TRADERS",
        "P",
    )
    assert normalise_name("Ｒａｍｅｓｈ Kumar").tokens == (
        "RAMESH",
        "KUMAR",
    )  # names: width is unified (NFKC)
