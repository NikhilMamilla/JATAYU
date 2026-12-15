"""Generator batch W2-SW-12 (R-SW-06): identifiers stay visibly synthetic and well-formed, the new
document fields carry evidence, and no evidence id generated before the batch moved.

Development seeds 1-20 only; the hold-out seeds 1000-1019 are never generated here.
The GSTIN checksum algorithm lives in this file only (R-SW-06 (b)): the generator must not be
able to produce a GSTIN that passes it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from synthetic.generator.bundle import CaseBundle
from tests.synthetic.conftest import ALL_SCENARIOS

from saakshya.contracts.ids import parse_ev_id

DEV_SEEDS = range(1, 21)
HOLD_OUT = range(1000, 1020)
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
PAN_HOLDER_TYPES = frozenset("PCHFATBLJG")
UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")
_BASE36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_checksum_ok(gstin: str) -> bool:
    """The real GSTIN check character (mod-36 Luhn over the first 14 characters)."""
    total = 0
    for index, char in enumerate(gstin[:14]):
        product = _BASE36.index(char) * (1 if index % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _BASE36[(36 - total % 36) % 36] == gstin[14]


def bundles() -> Iterator[tuple[str, int, CaseBundle]]:
    assert not set(DEV_SEEDS) & set(HOLD_OUT)
    for name in sorted(ALL_SCENARIOS):
        for seed in DEV_SEEDS:
            bundle, _label = ALL_SCENARIOS[name](seed)  # type: ignore[operator]
            yield name, seed, bundle


def test_checksum_helper_against_a_published_sample() -> None:
    # the sample GSTIN printed in public GST documentation, and one character changed
    assert gstin_checksum_ok("27AAPFU0939F1ZV")
    assert not gstin_checksum_ok("27AAPFU0939F1ZW")


def test_every_generated_gstin_fails_the_real_checksum() -> None:
    valid = [
        (name, seed, app.gstin)
        for name, seed, bundle in bundles()
        for app in bundle.loan_applications
        if app.gstin is not None and gstin_checksum_ok(app.gstin)
    ]
    assert valid == []


def test_gstin_has_state_code_36_and_the_company_pan() -> None:
    # R-SW-06 (b) state code 36; R-SW-08 (c) holder letter C (the applicants are companies)
    for name, seed, bundle in bundles():
        for app in bundle.loan_applications:
            assert app.gstin is not None and app.pan is not None, (name, seed)
            assert app.gstin[:2] == "36" and app.gstin[12:14] == "1Z", (name, seed)
            assert app.pan[3] == "C", (name, seed)


def test_embedded_pan_is_well_formed_and_is_the_applicants() -> None:
    for name, seed, bundle in bundles():
        for app in bundle.loan_applications:
            assert app.gstin is not None and app.pan is not None, (name, seed)
            embedded = app.gstin[2:12]
            assert PAN_RE.fullmatch(embedded), (name, seed)
            assert embedded[3] in PAN_HOLDER_TYPES, (name, seed)
            assert embedded == app.pan, (name, seed)


def test_udyam_number_has_the_portal_format() -> None:
    for name, seed, bundle in bundles():
        for record in bundle.udyam_records:
            assert record.registration_number is not None
            assert UDYAM_RE.fullmatch(record.registration_number), (name, seed)
            assert record.registration_number == f"UDYAM-TS-00-{seed:07d}"


def test_bureau_report_kind_and_history_with_evidence() -> None:
    for name, seed, bundle in bundles():
        for report in bundle.bureau_reports:
            assert (report.report_kind, report.history_months) == ("COMMERCIAL", 60), (name, seed)
            assert {"report_kind", "history_months"} <= set(report.field_ev_ids)


def _rows(field_ev_ids: dict[str, str]) -> dict[str, int]:
    return {name: parse_ev_id(ev).row for name, ev in field_ev_ids.items() if ev.count(":F:")}


def test_new_fields_cite_evidence_after_the_original_rows() -> None:
    # the rows the generator gave before W2-SW-12 stay where they were (backward compatible)
    for name, seed, bundle in bundles():
        for app in bundle.loan_applications:
            assert _rows(app.field_ev_ids) == {
                "purpose": 1,
                "requested_amount_paise": 2,
                "applicant_name": 3,
                "date_of_commencement": 4,
                "gstin": 5,
                "pan": 6,
            }, (name, seed)
        for fs in bundle.financial_statements:
            assert _rows(fs.field_ev_ids) == {
                "depreciation_paise": 1,
                "finance_cost_paise": 2,
                "profit_after_tax_paise": 3,
                "revenue_from_operations_paise": 4,
                "current_maturities_ltd_paise": 5,
            }, (name, seed)
        for report in bundle.bureau_reports:
            assert _rows(report.field_ev_ids) == {
                "bureau_score": 1,
                "name": 2,
                "history_months": 3,
                "report_kind": 4,
                # R-RS-03: the four scorecard factors, after the four rows above (none moved)
                "dpd30_12m_count": 5,
                "dpd90_24m_count": 6,
                "enquiries_6m_count": 7,
                "utilisation_bp": 8,
            }, (name, seed)
        for record in bundle.udyam_records:
            # W3-NK-03: pan and enterprise_class (POL-UDY-001) after the two rows that existed
            assert _rows(record.field_ev_ids) == {
                "name": 1,
                "registration_number": 2,
                "enterprise_class": 3,
                "pan": 4,
                "nic_code": 5,
            }, (name, seed)


def test_udyam_pan_and_enterprise_class_evidence_quotes_the_value() -> None:
    for name, seed, bundle in bundles():
        by_id = {e.ev_id: e for e in bundle.evidence}
        for record, app in zip(bundle.udyam_records, bundle.loan_applications, strict=True):
            assert record.pan == app.pan and record.enterprise_class == "MICRO", (name, seed)
            for field_name, value in (
                ("pan", record.pan),
                ("enterprise_class", record.enterprise_class),
            ):
                ev = by_id[record.field_ev_ids[field_name]]
                assert parse_ev_id(ev.ev_id).kind == "F", (name, seed, field_name)
                assert ev.doc_id == record.doc_id and ev.text_excerpt == value, (
                    name,
                    seed,
                    field_name,
                )


def test_udyam_nic_code_is_a_five_digit_nic_2008_subclass_with_evidence() -> None:
    expected = {"A_clean": "10611", "C_hidden_instruction": "25920"}
    for name, seed, bundle in bundles():
        by_id = {e.ev_id: e for e in bundle.evidence}
        for record in bundle.udyam_records:
            code = record.nic_code
            assert code is not None and len(code) == 5 and code.isdigit(), (name, seed)
            assert code[:2] == "10" or code[:2] == "25", (name, seed)  # manufacturing, allowed
            assert name not in expected or code == expected[name], (name, seed)
            ev = by_id[record.field_ev_ids["nic_code"]]
            assert ev.doc_id == record.doc_id and ev.text_excerpt == code, (name, seed)
