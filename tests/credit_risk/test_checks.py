"""T-CRK-01..12: `KYC_MATCH` and `UDYAM_VALID` rules (`agents/credit_risk/checks.py`). Rishith. All data is synthetic."""

from __future__ import annotations

import pytest

from saakshya.agents.credit_risk.checks import kyc_match, udyam_valid
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)

pytestmark = pytest.mark.unit

_PAN = "ABCFS1234K"
_NAME = "SHREE GANESH TRADERS PVT LTD"


def _ev(doc: str, row: int) -> str:
    return make_ev_id(doc * 64, "F", 1, row)


def _kyc(**over: object) -> KycPack:
    data: dict[str, object] = {
        "subject": "APPLICANT",
        "name": _NAME,
        "pan": _PAN,
        "field_ev_ids": {"name": _ev("a", 1), "pan": _ev("a", 2)},
    }
    return KycPack.model_validate({**data, **over})


def _app(**over: object) -> LoanApplication:
    data: dict[str, object] = {
        "case_id": "CASE-T001",
        "doc_id": "DOC-APP-1",
        "requested_amount_paise": 50_000_000,
        "tenure_months": 24,
        "purpose": "working capital",
        "applicant_name": "Shree Ganesh Traders Private Limited",
        "pan": _PAN,
        "gstin": f"27{_PAN}1Z5",
        "field_ev_ids": {"applicant_name": _ev("b", 1), "pan": _ev("b", 2), "gstin": _ev("b", 3)},
    }
    return LoanApplication.model_validate({**data, **over})


def _udyam(**over: object) -> UdyamRecord:
    data: dict[str, object] = {
        "case_id": "CASE-T001",
        "doc_id": "DOC-UDY-1",
        "registration_number": "UDYAM-MH-01-0000001",
        "name": _NAME,
        "pan": _PAN,
        "enterprise_class": "MICRO",
        "field_ev_ids": {
            "registration_number": _ev("c", 1),
            "name": _ev("c", 2),
            "pan": _ev("c", 3),
            "enterprise_class": _ev("c", 4),
        },
    }
    return UdyamRecord.model_validate({**data, **over})


def test_t_crk_01_all_match_gives_1_citing_every_compared_field() -> None:
    result = kyc_match(applicant_kyc=_kyc(), application=_app(), bureau=None)
    assert result.value == 1 and result.issues == () and result.missing == ()
    assert set(result.ev_ids) == {_ev("a", 1), _ev("a", 2), _ev("b", 1), _ev("b", 2), _ev("b", 3)}


@pytest.mark.parametrize("kyc_present", [True, False])
def test_t_crk_02_no_kyc_pack_or_no_application_is_never_a_match(kyc_present: bool) -> None:
    """Regression: with nothing compared, the result must be INCONCLUSIVE (None), never 1."""
    result = kyc_match(
        applicant_kyc=_kyc() if kyc_present else None,
        application=None if kyc_present else _app(),
        bureau=None,
    )
    assert result.value is None
    assert result.missing == ("MISSING_SOURCE:KYC_MATCH",)


def test_t_crk_03_pan_mismatch_gives_0_and_a_critical_finding_with_both_sides() -> None:
    result = kyc_match(applicant_kyc=_kyc(), application=_app(pan="ABCFS9999K"), bureau=None)
    assert result.value == 0
    (issue,) = [i for i in result.issues if i.params["field"] == "PAN"]
    assert issue.code == "KYC_IDENTITY_MISMATCH" and issue.severity.value == "CRITICAL"
    assert issue.ev_ids == tuple(sorted((_ev("a", 2), _ev("b", 2))))


def test_t_crk_04_gstin_with_another_pan_is_a_mismatch() -> None:
    result = kyc_match(applicant_kyc=_kyc(), application=_app(gstin="27ABCFS9999K1Z5"), bureau=None)
    assert result.value == 0
    assert [i.params["field"] for i in result.issues] == ["GSTIN_PAN"]


def test_t_crk_05_gstin_with_unknown_state_code_is_listed_not_decisive() -> None:
    result = kyc_match(applicant_kyc=_kyc(), application=_app(gstin=f"00{_PAN}1Z5"), bureau=None)
    assert result.value == 1
    assert "INVALID_ID:GSTIN:UNKNOWN_STATE_CODE" in result.missing


def test_t_crk_06_possible_name_keeps_1_and_raises_a_medium_finding() -> None:
    result = kyc_match(
        applicant_kyc=_kyc(),
        application=_app(applicant_name="SHREE GANESH TRADERS LLP"),
        bureau=None,
    )
    assert result.value == 1
    (issue,) = result.issues
    assert issue.code == "KYC_IDENTITY_POSSIBLE" and issue.params["match_level"] == "POSSIBLE"


def test_t_crk_07_uncited_application_name_makes_kyc_match_inconclusive() -> None:
    app = _app(field_ev_ids={"pan": _ev("b", 2), "gstin": _ev("b", 3)})
    result = kyc_match(applicant_kyc=_kyc(), application=app, bureau=None)
    assert result.value is None
    assert "NO_EVIDENCE:KYC_MATCH:NAME:APPLICATION" in result.missing


def test_t_crk_08_bureau_name_mismatch_is_caught_when_the_report_is_there() -> None:
    bureau = BureauReport(
        case_id="CASE-T001",
        doc_id="DOC-BUR-1",
        report_kind="COMMERCIAL",
        name="RAVI LAL ENTERPRISES",
        pan=_PAN,
        field_ev_ids={"name": _ev("d", 1), "pan": _ev("d", 2)},
    )
    result = kyc_match(applicant_kyc=_kyc(), application=_app(), bureau=bureau)
    assert result.value == 0
    assert [(i.params["field"], i.params["doc_pair"]) for i in result.issues] == [
        ("NAME", "KYC/BUREAU")
    ]


def test_t_crk_09_valid_udyam_record_gives_1() -> None:
    result = udyam_valid(records=(_udyam(),), applicant_kyc=_kyc())
    assert result.value == 1 and result.issues == ()


@pytest.mark.parametrize(
    ("over", "failed"),
    [
        ({"registration_number": "UDYAM-SYN-0001"}, "FORMAT"),
        ({"name": "RAVI LAL ENTERPRISES"}, "NAME"),
        ({"pan": "ABCFS9999K"}, "PAN"),
        ({"enterprise_class": None}, "ENTERPRISE_CLASS"),
    ],
)
def test_t_crk_10_each_udyam_check_fails_with_its_name(
    over: dict[str, object], failed: str
) -> None:
    result = udyam_valid(records=(_udyam(**over),), applicant_kyc=_kyc())
    assert result.value == 0
    (issue,) = result.issues
    assert issue.code == "UDYAM_INVALID" and issue.params == {"failed_check": failed}
    assert issue.ev_ids


def test_t_crk_11_no_or_two_udyam_records_is_inconclusive() -> None:
    assert udyam_valid(records=(), applicant_kyc=_kyc()).value is None
    two = udyam_valid(records=(_udyam(), _udyam(doc_id="DOC-UDY-2")), applicant_kyc=_kyc())
    assert two.value is None and two.missing == ("AMBIGUOUS_SOURCE:UDYAM_RECORD",)


def test_t_crk_12_udyam_without_a_kyc_anchor_cannot_pass() -> None:
    result = udyam_valid(records=(_udyam(),), applicant_kyc=None)
    assert result.value is None
    assert set(result.missing) == {"UNCHECKED:UDYAM_VALID:NAME", "UNCHECKED:UDYAM_VALID:PAN"}


def _gst(name: str | None) -> GstReturn:
    return GstReturn.model_construct(legal_name=name, field_ev_ids={"legal_name": _ev("d", 1)})


def _accounts(name: str | None) -> FinancialStatements:
    return FinancialStatements.model_construct(
        entity_name=name, field_ev_ids={"entity_name": _ev("e", 1)}
    )


def _bank(name: str | None, role: str = "APPLICANT") -> BankStatement:
    return BankStatement.model_construct(
        holder_name=name, holder_role=role, field_ev_ids={"holder_name": _ev("f", 1)}
    )


def test_every_paper_of_the_same_business_is_a_match() -> None:
    got = kyc_match(
        applicant_kyc=_kyc(),
        application=_app(),
        bureau=None,
        gst_returns=(_gst("Shree Ganesh Traders Private Limited"),),
        accounts=(_accounts(_NAME),),
        statements=(
            _bank("M/S SHREE GANESH TRADERS PVT LTD"),
            _bank("KAVYA AGENCIES", "RELATED_ENTITY"),
        ),
    )
    assert got.value == 1 and got.issues == ()


@pytest.mark.parametrize(
    ("papers", "label"),
    [
        ({"gst_returns": (_gst("SUNDAR EXPORTS"),)}, "KYC/GST RETURN"),
        ({"accounts": (_accounts("SUNDAR EXPORTS"),)}, "KYC/FINANCIAL STATEMENTS"),
        ({"statements": (_bank("SUNDAR EXPORTS"),)}, "KYC/BANK STATEMENT"),
    ],
)
def test_a_paper_of_another_company_is_a_critical_mismatch(
    papers: dict[str, object], label: str
) -> None:
    got = kyc_match(applicant_kyc=_kyc(), application=_app(), bureau=None, **papers)  # type: ignore[arg-type]
    assert got.value == 0 and [i.params["doc_pair"] for i in got.issues] == [label]


def test_a_paper_that_prints_no_name_decides_nothing() -> None:
    got = kyc_match(
        applicant_kyc=_kyc(),
        application=_app(),
        bureau=None,
        gst_returns=(_gst(None),),
        accounts=(_accounts(None),),
        statements=(_bank(None),),
    )
    assert got.value == 1 and got.issues == ()
