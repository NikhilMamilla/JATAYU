"""Scorecard fact table (`agents/credit_risk/facts.py`): CCR-003/004 supplement A6-A9, 0.2.3 UNKNOWN rules. Rishith.

All data is synthetic. T-CRF-01..14.
"""

from __future__ import annotations

import random
from datetime import date
from decimal import Decimal

import pytest
from tests.scoring.helpers import real

from saakshya.agents.credit_risk.facts import FactTable, build_fact_table
from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BureauReport, KycPack, LoanApplication
from saakshya.contracts.period import Period
from saakshya.kernel.scoring import Fact, score
from saakshya.kernel.scoring.vintage import whole_calendar_months

pytestmark = pytest.mark.unit

_CASE = "11111111-1111-1111-1111-111111111111"
_DOC = "22222222-2222-2222-2222-222222222222"
_TODAY = date(2026, 12, 3)
_RANGE = Period(
    kind="RANGE", start=date(2025, 12, 1), end=date(2026, 11, 30), label="2025-12-01..2026-11-30"
)
_RANGE_6M = Period(
    kind="RANGE", start=date(2026, 6, 1), end=date(2026, 11, 30), label="2026-06-01..2026-11-30"
)
_MONTH = Period(kind="MONTH", start=date(2026, 11, 1), end=date(2026, 11, 30), label="2026-11")
_FY = Period(kind="FY", start=date(2025, 4, 1), end=date(2026, 3, 31), label="FY2025-26")


def _ev(n: int, kind: str = "T") -> str:
    return make_ev_id("e" * 64, kind, 1, n)


def _metric(code: str, value: int | Decimal | None, unit: str, n: int, **over: object) -> Metric:
    fields: dict[str, object] = {
        "metric_id": f"55555555-5555-5555-5555-{n:012d}",
        "code": code,
        "value": value,
        "unit": unit,
        "formula_id": f"{code}_V1",
        "formula_version": 1,
        "input_ev_ids": (_ev(n),),
        "period": _FY if code == "DSCR" else _RANGE,
        "status": MetricStatus.OK,
        "agent": AgentName.FRAUD if code == "BANK_TO_GST_RATIO" else AgentName.CASH_FLOW,
        "run_no": 1,
    }
    fields.update(over)
    return Metric.model_validate(fields)


def _clean_metrics() -> list[Metric]:
    return [
        _metric("ABB", 84_250_000, "PAISE", 1),
        _metric("BOUNCE_COUNT", 0, "COUNT", 2, period=_RANGE_6M),
        _metric("CASH_DEPOSIT_SHARE", 1200, "BPS", 3),
        _metric("MONTHS_COVERED", 12, "MONTHS", 4),
        _metric("DSCR", Decimal("1.6200"), "RATIO", 5),
        _metric("BANK_TO_GST_RATIO", Decimal("0.9700"), "RATIO", 6),
        # other periods of the same codes exist and are ignored (A6): never a second candidate
        _metric("BANK_TO_GST_RATIO", Decimal("0.5000"), "RATIO", 7, period=_MONTH),
        _metric("ABB", 1, "PAISE", 8, period=_MONTH),
    ]


def _fraud(n: int, severity: Severity, **over: object) -> Finding:
    fields: dict[str, object] = {
        "finding_id": f"66666666-6666-6666-6666-{n:012d}",
        "code": "CIRCULAR_TRADING",
        "severity": severity,
        "basis": FactBasis.RISK_INDICATOR,
        "agent": AgentName.FRAUD,
        "run_no": 1,
        "summary": "synthetic circular trading",
        "params": {
            "cycle_len": 3,
            "cycle_party_keys": "A>B>C",
            "cycle_total_paise": 100,
            "amount_spread_bp": 100,
            "elapsed_days": 10,
            "match_level": "EXACT",
        },
        "ev_ids": (_ev(100 + n),),
    }
    fields.update(over)
    return Finding.model_validate(fields)


def _hidden_text(n: int) -> Finding:
    return Finding(
        finding_id=f"77777777-7777-7777-7777-{n:012d}",
        code="HIDDEN_TEXT",
        severity=Severity.CRITICAL,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.INTAKE,
        run_no=1,
        summary="synthetic hidden text",
        params={"signal_kind": "HIDDEN_TEXT", "signal_count": 1},
        ev_ids=(_ev(200 + n, "S"),),
    )


def _bureau(**over: object) -> BureauReport:
    fields: dict[str, object] = {
        "case_id": _CASE,
        "doc_id": _DOC,
        "bureau_score": 760,
        "history_months": 48,
        "report_kind": "COMMERCIAL",
        "dpd30_12m_count": 0,
        "dpd90_24m_count": 0,
        "utilisation_bp": 2500,
        "enquiries_6m_count": 1,
        "field_ev_ids": {
            f: _ev(300 + i, "F")
            for i, f in enumerate(
                (
                    "bureau_score",
                    "history_months",
                    "dpd30_12m_count",
                    "dpd90_24m_count",
                    "utilisation_bp",
                    "enquiries_6m_count",
                )
            )
        },
    }
    fields.update(over)
    return BureauReport.model_validate(fields)


def _application(commencement: date | None = date(2020, 12, 3)) -> LoanApplication:
    return LoanApplication(
        case_id=_CASE,
        doc_id=_DOC,
        requested_amount_paise=2_500_000_000,
        tenure_months=36,
        purpose="working capital",
        date_of_commencement=commencement,
        field_ev_ids={"date_of_commencement": _ev(400, "F")} if commencement else {},
    )


def _kyc(subject: str = "APPLICANT") -> KycPack:
    return KycPack.model_validate({"subject": subject, "name": "SYNTHETIC TRADERS"})


def _table(**over: object) -> FactTable:
    kwargs: dict[str, object] = {
        "run_no": 1,
        "today": _TODAY,
        "metrics": _clean_metrics(),
        "findings": [],
        "bureau_reports": [_bureau()],
        "loan_applications": [_application()],
        "kyc_packs": [_kyc()],
        "fraud_completed": True,
    }
    kwargs.update(over)
    return build_fact_table(**kwargs)  # type: ignore[arg-type]


def test_t_crf_01_clean_inputs_give_every_fact_but_kyc_match() -> None:
    table = _table()
    assert table.facts["ABB"] == Fact(84_250_000, (_ev(1),))
    assert table.facts["BOUNCE_COUNT"].value == 0
    assert table.facts["DSCR"].value == Decimal("1.62")
    assert table.facts["BANK_TO_GST_RATIO"] == Fact(Decimal("0.97"), (_ev(6),))
    assert table.facts["BUREAU_DPD30_12M"] == Fact(0, (_ev(302, "F"),))
    assert table.facts["BUREAU_DPD90_24M"] == Fact(0, (_ev(303, "F"),))
    assert table.facts["VINTAGE_MONTHS"] == Fact(72, (_ev(400, "F"),))
    assert table.facts["FRAUD_CRITICAL_COUNT"].value == 0
    assert "KYC_MATCH" not in table.facts  # produced by the identity checks, not here
    assert table.missing == ()
    assert table.applicant_kyc is not None


@pytest.mark.parametrize("code", ["BANK_TO_GST_RATIO", "ABB", "DSCR", "BOUNCE_COUNT"])
def test_t_crf_02_two_candidates_are_ambiguous_never_first_wins(code: str) -> None:
    """A6/A9: a second metric of the same code, producer, run and period kind makes the fact MISSING."""
    first = next(m for m in _clean_metrics() if m.code == code)
    twin = first.model_copy(update={"metric_id": "55555555-5555-5555-5555-999999999999"})
    table = _table(metrics=[*_clean_metrics(), twin])
    assert code not in table.facts
    assert f"AMBIGUOUS_METRIC:{code}" in table.missing


def test_t_crf_03_selection_is_by_period_kind_producer_and_run() -> None:
    others = [
        _metric("DSCR", Decimal("9.0000"), "RATIO", 20, period=_RANGE),  # DSCR must be FY
        _metric("ABB", 7, "PAISE", 21, agent=AgentName.FRAUD),  # wrong producer
        _metric("MONTHS_COVERED", 3, "MONTHS", 22, run_no=2),  # another run
    ]
    table = _table(metrics=[*_clean_metrics(), *others])
    assert table.facts["DSCR"].value == Decimal("1.62")
    assert table.facts["ABB"].value == 84_250_000
    assert table.facts["MONTHS_COVERED"].value == 12
    assert table.missing == ()


def test_t_crf_04_no_candidate_or_inconclusive_metric_is_missing() -> None:
    inconclusive = _metric(
        "DSCR",
        None,
        "RATIO",
        5,
        status=MetricStatus.INCONCLUSIVE,
        inconclusive_reason="NO_FINANCIALS",
    )
    metrics = [m for m in _clean_metrics() if m.code not in ("DSCR", "CASH_DEPOSIT_SHARE")]
    table = _table(metrics=[*metrics, inconclusive])
    assert "DSCR" not in table.facts and "CASH_DEPOSIT_SHARE" not in table.facts
    assert table.missing == ("INCONCLUSIVE_METRIC:DSCR", "MISSING_METRIC:CASH_DEPOSIT_SHARE")


def test_t_crf_05_unit_mismatch_is_missing_not_coerced() -> None:
    wrong = _metric("CASH_DEPOSIT_SHARE", 12, "COUNT", 3)
    metrics = [m for m in _clean_metrics() if m.code != "CASH_DEPOSIT_SHARE"]
    assert "UNIT_MISMATCH:CASH_DEPOSIT_SHARE" in _table(metrics=[*metrics, wrong]).missing


def test_t_crf_06_fraud_counts_are_open_fraud_findings_only() -> None:
    """A7: CLEARED fraud findings, other runs and Intake scan findings are not counted."""
    findings = [
        _fraud(1, Severity.CRITICAL),
        _fraud(2, Severity.HIGH),
        _fraud(3, Severity.HIGH),
        _fraud(4, Severity.HIGH, status=ObjectionStatus.CLEARED),
        _fraud(5, Severity.CRITICAL, run_no=2),
        _fraud(6, Severity.MEDIUM),
        _hidden_text(1),
    ]
    table = _table(findings=findings)
    assert table.facts["FRAUD_CRITICAL_COUNT"].value == 1
    assert table.facts["FRAUD_HIGH_COUNT"].value == 2
    assert table.counted_finding_ids["FRAUD_HIGH_COUNT"] == (
        "66666666-6666-6666-6666-000000000002",
        "66666666-6666-6666-6666-000000000003",
    )


def test_t_crf_07_fraud_counts_missing_when_fraud_did_not_complete() -> None:
    table = _table(fraud_completed=False)
    assert "FRAUD_CRITICAL_COUNT" not in table.facts
    assert {"MISSING_SOURCE:FRAUD_CRITICAL_COUNT", "MISSING_SOURCE:FRAUD_HIGH_COUNT"} <= set(
        table.missing
    )
    result = score(real(), {**table.facts, "KYC_MATCH": Fact(1, (_ev(500, "F"),))})
    assert result.grade == "INCONCLUSIVE"  # never "zero fraud" by default


@pytest.mark.parametrize("kind", ["UNKNOWN", "CONSUMER"])
def test_t_crf_08_only_a_commercial_bureau_is_the_applicants(kind: str) -> None:
    table = _table(bureau_reports=[_bureau(report_kind=kind)])
    assert not any(name.startswith("BUREAU_") for name in table.facts)
    assert "MISSING_SOURCE:BUREAU_REPORT" in table.missing
    two = _table(bureau_reports=[_bureau(), _bureau(bureau_score=500)])
    assert "AMBIGUOUS_SOURCE:BUREAU_REPORT" in two.missing
    assert "BUREAU_SCORE" not in two.facts


def test_t_crf_09_a_none_bureau_field_is_missing_and_never_guessed() -> None:
    table = _table(bureau_reports=[_bureau(history_months=None)])
    assert "BUREAU_HISTORY_MONTHS" not in table.facts
    assert table.missing == ("MISSING_FIELD:BUREAU_HISTORY_MONTHS",)
    assert score(real(), {**table.facts, "KYC_MATCH": Fact(1, (_ev(500, "F"),))}).thin_file


@pytest.mark.parametrize(
    ("packs", "reason"),
    [
        ([_kyc("UNKNOWN")], "MISSING_SOURCE:KYC_APPLICANT"),
        ([_kyc("PROMOTER")], "MISSING_SOURCE:KYC_APPLICANT"),
        ([_kyc(), _kyc()], "AMBIGUOUS_SOURCE:KYC_APPLICANT"),
    ],
)
def test_t_crf_10_unknown_kyc_subject_is_never_the_applicant(
    packs: list[KycPack], reason: str
) -> None:
    table = _table(kyc_packs=packs)
    assert table.applicant_kyc is None
    assert {reason, "MISSING_SOURCE:KYC_MATCH"} <= set(table.missing)


def test_t_crf_11_vintage_is_whole_calendar_months_from_the_clock() -> None:
    """A8: commencement -> today (ctx.clock), whole months; future or absent dates are missing."""
    assert (
        _table(loan_applications=[_application(date(2026, 1, 4))]).facts["VINTAGE_MONTHS"].value
        == 10
    )
    assert "VINTAGE_MONTHS" not in _table(loan_applications=[_application(None)]).facts
    future = _table(loan_applications=[_application(date(2027, 1, 1))])
    assert future.missing == ("INVALID_DATE:VINTAGE_MONTHS",)
    assert "MISSING_SOURCE:LOAN_APPLICATION" in _table(loan_applications=[]).missing


@pytest.mark.parametrize(
    ("start", "today", "months"),
    [
        (date(2026, 1, 15), date(2026, 2, 14), 0),
        (date(2026, 1, 15), date(2026, 2, 15), 1),
        (date(2028, 1, 31), date(2028, 2, 29), 1),  # a shorter month counts on its last day
        (date(2027, 1, 31), date(2027, 2, 28), 1),
        (date(2020, 12, 3), date(2026, 12, 3), 72),
        (date(2026, 12, 3), date(2026, 12, 3), 0),
        (date(2026, 12, 4), date(2026, 12, 3), None),
    ],
)
def test_t_crf_12_whole_calendar_months(start: date, today: date, months: int | None) -> None:
    assert whole_calendar_months(start, today) == months


def test_t_crf_13_result_does_not_depend_on_input_order() -> None:
    """Determinism guard (A6/A9): shuffling metrics and findings changes nothing, including the score."""
    metrics = _clean_metrics()
    findings = [_fraud(1, Severity.HIGH), _fraud(2, Severity.HIGH), _hidden_text(1)]
    baseline = _table(metrics=metrics, findings=findings)
    kyc = {"KYC_MATCH": Fact(1, (_ev(500, "F"),))}
    base_score = score(real(), {**baseline.facts, **kyc})
    rng = random.Random(20261203)
    for _ in range(25):
        shuffled_m, shuffled_f = metrics[:], findings[:]
        rng.shuffle(shuffled_m)
        rng.shuffle(shuffled_f)
        table = _table(metrics=shuffled_m, findings=shuffled_f)
        assert table == baseline
        assert score(real(), {**table.facts, **kyc}) == base_score


def test_t_crf_14_ambiguity_is_order_independent_too() -> None:
    """With two RANGE BANK_TO_GST_RATIO candidates, every order gives MISSING, never one of the values."""
    metrics = [*_clean_metrics(), _metric("BANK_TO_GST_RATIO", Decimal("2.0000"), "RATIO", 30)]
    rng = random.Random(7)
    for _ in range(10):
        rng.shuffle(metrics)
        table = _table(metrics=metrics)
        assert "BANK_TO_GST_RATIO" not in table.facts
        assert "AMBIGUOUS_METRIC:BANK_TO_GST_RATIO" in table.missing
