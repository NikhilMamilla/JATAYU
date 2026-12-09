"""T-RUN-60..: the `parse_bank` task, directly and through a real child process."""

from __future__ import annotations

from dataclasses import asdict

import pytest
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.clean import build_scenario_a
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.child import tasks
from saakshya.ingestion.child.parent import run_in_child
from saakshya.ingestion.child.results import BankParseReport
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

A = build_scenario_a(1)[0].bank_statements[0]
TASK = "saakshya.ingestion.child.tasks:parse_bank"


def via_child(data: bytes, limits: IngestLimits | None = None) -> BankParseReport:
    outcome = run_in_child(
        TASK, data, limits=limits or IngestLimits(), result_model=BankParseReport
    )
    assert outcome.result is not None, outcome.error_code
    return outcome.result


def test_run_60_a_statement_comes_back_through_a_real_child_validated() -> None:
    report = via_child(render_bank_statement(A).pdf)
    assert report.failure_code is None and report.statement is not None
    assert len(report.statement.rows) == len(A.transactions)
    assert report.statement.breaks == () and report.statement.profile_id == "SYNTHETIC-BANK-ONE-L1"
    direct = BankParseReport.model_validate_json(
        tasks.parse_bank(render_bank_statement(A).pdf, {"limits": asdict(IngestLimits())})
    )
    assert direct == report  # the child process changes nothing


def test_run_61_a_tampered_statement_reports_its_break_through_the_child() -> None:
    report = via_child(render_bank_statement(A, Variant.TAMPERED, row=4).pdf)
    assert report.statement is not None
    assert [(b.kind, b.index) for b in report.statement.breaks if b.kind == "ROW"] == [("ROW", 4)]


@pytest.mark.parametrize(
    ("data", "code"),
    [(b"", "E-ING-003"), (b"garbage" * 100, "E-ING-003"), (make_pdf(pages=2), "E-ING-004")],
)
def test_run_62_a_file_that_cannot_be_parsed_is_a_structured_failure_not_a_crash(
    data: bytes, code: str
) -> None:
    report = via_child(data)
    assert report.statement is None and report.failure_code == code and report.failure_detail


def test_run_63_more_pages_than_the_limit_is_a_structured_failure() -> None:
    many = A.model_copy(update={"transactions": A.transactions * 6})
    report = via_child(render_bank_statement(many).pdf, IngestLimits(max_pages=1))
    assert report.statement is None and report.failure_code == "E-ING-003"


def test_run_64_a_statement_over_the_row_limit_is_e_ing_006(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "MAX_TXNS_PER_STATEMENT", 3)
    report = BankParseReport.model_validate_json(
        tasks.parse_bank(render_bank_statement(A).pdf, {"limits": asdict(IngestLimits())})
    )
    assert report.statement is None and report.failure_code == "E-ING-006"


def test_run_65_in_process_a_failed_parse_is_a_structured_failure() -> None:
    report = BankParseReport.model_validate_json(
        tasks.parse_bank(b"garbage", {"limits": asdict(IngestLimits())})
    )
    assert report.statement is None and report.failure_code == "E-ING-003"
