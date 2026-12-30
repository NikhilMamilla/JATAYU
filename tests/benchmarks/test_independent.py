"""T-IND-01..07: the independent document benchmark (night build S2). Synthetic data only."""

from __future__ import annotations

import ast
import json
from pathlib import Path
from typing import Any

import pytest
from benchmarks.independent import documents, run
from benchmarks.independent.documents import BUILDERS

from saakshya.ingestion.normalize.counterparty import counterparty_of
from saakshya.ingestion.parsers.application.parse import parse_application
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement
from saakshya.ingestion.parsers.bureau.parse import parse_bureau_report
from saakshya.ingestion.parsers.financials.parse import parse_financial_statements
from saakshya.ingestion.parsers.gst.parse import parse_gst3b
from saakshya.ingestion.parsers.kyc.parse import parse_kyc
from saakshya.ingestion.parsers.udyam.parse import parse_udyam

pytestmark = pytest.mark.unit
HERE = Path(documents.__file__).resolve().parent
FORBIDDEN = ("synthetic.renderers", "synthetic.generator", "synthetic.lab", "synthetic.scenarios")


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    names |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    return names


def test_t_ind_01_the_documents_import_nothing_from_our_generator() -> None:
    """The drawing code may not reuse our renderers, generator, lab or scenarios; the runner neither."""
    for name in ("documents.py", "run.py"):
        for module in _imports(HERE / name):
            assert not module.startswith(FORBIDDEN), (name, module)
            assert not module.startswith("synthetic"), (name, module)
            assert not module.startswith("tests"), (name, module)


def test_t_ind_02_the_same_case_always_gives_the_same_bytes() -> None:
    for case_id in ("H1", "F1", "C3"):
        first, again = BUILDERS[case_id](), BUILDERS[case_id]()
        assert [p.pdf for p in first.papers] == [p.pdf for p in again.papers]


def test_t_ind_03_expected_has_the_fourteen_cases_of_the_plan() -> None:
    data = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    assert data["written_before_the_first_run"] is True
    cases = data["cases"]
    groups = [c["group"] for c in cases]
    assert (groups.count("honest"), groups.count("fraud")) == (5, 4)
    assert (groups.count("changed_papers"), groups.count("safety")) == (3, 2)
    assert [c["id"] for c in cases] == list(BUILDERS)
    assert [c["id"] for c in cases if c.get("expected_miss")] == ["C3"]
    assert [c["id"] for c in cases if c.get("pending")] == ["S2"]


def _got(**over: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "findings": [],
        "objections": [],
        "policy": {},
        "documents": [{"slot": "BANK_STATEMENT", "status": "PARSED", "error": None}],
        "bank_statements": 1,
    }
    return {**base, **over}


def test_t_ind_04_the_judge_applies_each_rule_as_written() -> None:
    honest = {"should": "LEFT_ALONE"}
    assert run.judge(honest, _got())[0] == "right"
    assert run.judge(honest, _got(findings=["fraud:CIRCULAR_TRADING:CRITICAL"]))[0] == "wrong"
    assert run.judge(honest, _got(findings=["fraud:POSSIBLE_SAME_PARTY:LOW"]))[0] == "right"
    unread = _got(documents=[{"slot": "KYC", "status": "FAILED", "error": "E-ING-004"}])
    assert run.judge(honest, unread)[0] == "wrong"

    fraud = {"should": "CAUGHT", "codes": ["HIDDEN_TEXT", "CHK_SCAN_SIGNAL"]}
    assert run.judge(fraud, _got(objections=["CHK_SCAN_SIGNAL"])) == (
        "right",
        "caught by CHK_SCAN_SIGNAL",
    )
    assert run.judge(fraud, _got(findings=["cash_flow:BALANCE_BREAK:HIGH"])) == ("wrong", "missed")

    refused = {"should": "REFUSED", "document": "BANK_STATEMENT", "error_code": "E-ING-004"}
    no_bank = [{"slot": "BANK_STATEMENT", "status": "FAILED", "error": "E-ING-004"}]
    assert run.judge(refused, _got(documents=no_bank, bank_statements=0))[0] == "right"
    assert run.judge(refused, _got(documents=no_bank, bank_statements=1))[0] == "wrong"
    assert run.judge(refused, _got())[0] == "wrong"

    rule = {"should": "NOT_PASS", "rule_id": "POL-BNC-001", "pending": "Saket"}
    assert run.judge(rule, _got(policy={"POL-BNC-001": "PASS"}))[0] == "pending"
    rule.pop("pending")
    assert run.judge(rule, _got(policy={"POL-BNC-001": "PASS"}))[0] == "wrong"
    assert run.judge(rule, _got(policy={"POL-BNC-001": "UNKNOWN"}))[0] == "right"


def test_t_ind_05_the_honest_layouts_are_readable() -> None:
    """The documents of an honest case are drawn so the app can read them (the safety case is the one that is not)."""
    parsers = {
        "LOAN_APPLICATION": (parse_application, "application"),
        "KYC": (parse_kyc, "kyc"),
        "UDYAM": (parse_udyam, "udyam"),
        "BUREAU_REPORT": (parse_bureau_report, "bureau"),
        "FINANCIAL_STATEMENTS": (parse_financial_statements, "statements"),
        "GST_RETURN_3B": (parse_gst3b, None),
    }
    for paper in BUILDERS["H1"]().papers:
        if paper.slot == "BANK_STATEMENT":
            result = parse_bank_statement(paper.pdf)
            assert result.failure is None
            assert result.statement is not None
            assert result.statement.holder_name == "ANANTA SPICE TRADERS"
            continue
        parse, _ = parsers[paper.slot]
        report = parse(paper.pdf)
        assert getattr(report, "failure_code", None) is None, paper.slot


def test_t_ind_06_the_narrations_name_the_party_they_were_drawn_for() -> None:
    import random

    r = random.Random(3)
    for party in ("TARANG FOODS", "VARDHAN CAPITAL SERVICES", "SHUBHAM TRADELINKS"):
        for _ in range(20):
            assert counterparty_of(documents.money_in(r, party)) == party
            assert counterparty_of(documents.money_out(r, party)) == party


def test_t_ind_07_indian_grouping() -> None:
    assert documents.inr(0) == "0.00"
    assert documents.inr(1_234_567_89) == "12,34,567.89"
    assert documents.inr(99_999_99) == "99,999.99"
    with pytest.raises(ValueError):
        documents.inr(-1)


def test_t_ind_08_notes_are_added_after_the_table_and_change_no_count() -> None:
    plain = run.render({}, "abc1234")
    noted = run.render({}, "abc1234", "- C2: refused, not flagged.")
    assert "## Notes written after the run" not in plain
    assert noted.startswith(plain.rstrip("\n"))
    assert noted.rstrip("\n").endswith("- C2: refused, not flagged.")
    assert run.render({}, "abc1234", "  \n") == plain


def test_t_ind_09_a_pending_case_is_scored_once_its_change_is_merged() -> None:
    cases = run.expected()
    assert set(run.LANDED) <= {c for c, case in cases.items() if case.get("pending")}
    s2 = cases["S2"]
    assert s2.get("pending")  # expected.json is left as committed
    verdict, why = run.judge(s2, _got(policy={"POL-BNC-001": "FAIL"}))
    assert verdict == "right"
    assert why.endswith("merged in #442)")
    assert run.judge(s2, _got(policy={"POL-BNC-001": "PASS"}))[0] == "wrong"
    other = {**s2, "id": "S9"}
    assert run.judge(other, _got(policy={"POL-BNC-001": "FAIL"}))[0] == "pending"


def test_t_ind_10_a_later_run_has_its_own_report_and_heading() -> None:
    assert run.title_for(run.REPORT) == "Independent document benchmark (14 cases)"
    run2 = run.REPORT.with_name("independent_benchmark_run2.md")
    assert run.title_for(run2) == "Independent document benchmark (14 cases), run 2"
    assert run.render({}, "abc1234", title=run.title_for(run2)).startswith(
        "# Independent document benchmark (14 cases), run 2\n"
    )
    assert run.render({}, "abc1234").startswith("# Independent document benchmark (14 cases)\n")
