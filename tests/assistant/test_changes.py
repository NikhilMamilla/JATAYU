"""The comparison of two runs, without a store: what is gone, what stays, and what could not be checked."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from saakshya.assistant.changes import Row, Run, Statement, compare

pytestmark = pytest.mark.unit
PAPERS = {"BANK_STATEMENT": frozenset({"AAAAAA"}), "GST_RETURN_3B": frozenset({"BBBBBB"}), "KYC": frozenset({"CCCCCC"})}  # fmt: skip


def finding(code: str, *ev: str, severity: str = "HIGH", agent: str = "fraud") -> dict[str, Any]:
    return {"finding_id": "F", "code": code, "severity": severity, "agent": agent, "text": code, "ev_ids": list(ev)}  # fmt: skip


def rule(rule_id: str, outcome: str = "FAIL", kind: str = "HARD", seen: str = "1.10") -> dict[str, Any]:  # fmt: skip
    return {"rule_id": rule_id, "rule_kind": kind, "outcome": outcome, "observed_text": seen, "threshold_text": "GTE 1.25", "ev_ids": []}  # fmt: skip


def run(no: int, *findings: dict[str, Any], rules: tuple[dict[str, Any], ...] = (), grade: str = "A", points: int = 90, amount: int = 200_000_000, cover: str = "1.40", papers: Any = PAPERS, rows: Any = None, statements: Any = None, objections: tuple[dict[str, Any], ...] = ()) -> Run:  # fmt: skip
    review = {
        "findings": list(findings),
        "policy_results": list(rules),
        "objections": list(objections),
        "proposal": {
            "amount_paise": amount,
            "emi_paise": amount // 30,
            "tenure_months": 36,
            "risk_grade": grade,
            "binding_constraint": "REQUESTED",
        },
        "metrics": [{"code": "DSCR_PROFORMA", "value_text": cover, "unit": "RATIO"}],
    }
    return Run(no, review, (points, 100), papers, statements or (Statement("OWN", date(2025, 4, 1), date(2026, 3, 31)),), rows or {})  # fmt: skip


CIRCLE = finding("CIRCULAR_TRADING", "ev:AAAAAA:T:p001:r001", severity="CRITICAL")
ROW = {"ev:AAAAAA:T:p001:r001": Row("OWN", date(2025, 6, 1), "KAVYA", 100, "DEBIT")}


def test_a_new_problem_after_the_old_one() -> None:
    new = run(2, finding("KYC_IDENTITY_MISMATCH"), papers={**PAPERS, "KYC": frozenset({"DDDDDD"})})
    done = compare(run(1, CIRCLE, rows=ROW), new)
    assert (done.result, done.headline) == ("NEW", "Something new came up.")
    assert "One of the papers is in another name or PAN" in done.detail
    assert "The old problem is gone." in done.detail
    assert {r.state for r in done.rows} >= {"GONE", "NEW"}


def test_a_problem_stays_and_another_one_comes() -> None:
    done = compare(run(1, CIRCLE, rows=ROW), run(2, CIRCLE, finding("UDYAM_INVALID"), rows=ROW))
    assert done.result == "SAME" and "Something new came up too:" in done.detail


def test_gone_only_because_the_paper_is_missing_now() -> None:
    papers = {k: v for k, v in PAPERS.items() if k != "BANK_STATEMENT"}
    done = compare(run(1, CIRCLE, rows=ROW), run(2, papers=papers, statements=()))
    assert (done.result, done.headline) == ("UNCHECKED", "This could not be checked again.")
    assert "That is no improvement" in done.detail
    (row,) = [r for r in done.rows if r.state == "UNCHECKED"]
    assert row.now == "Could not be checked this time"


def test_gone_only_because_the_new_statement_is_about_other_days() -> None:
    short = (Statement("OWN", date(2025, 9, 1), date(2026, 3, 31)),)
    papers = {**PAPERS, "BANK_STATEMENT": frozenset({"EEEEEE"})}
    done = compare(run(1, CIRCLE, rows=ROW), run(2, papers=papers, statements=short))
    assert done.result == "UNCHECKED"


def test_gone_only_because_a_part_of_the_analysis_failed() -> None:
    failed = {"objection_id": "O", "code": "CHK_AGENT_FAILED", "text": "x", "status": "OPEN", "blocker_class": "HARD", "severity": "HIGH", "ev_ids": []}  # fmt: skip
    done = compare(run(1, CIRCLE, rows=ROW), run(2, objections=(failed,)))
    assert any(r.state == "UNCHECKED" for r in done.rows)
    assert "is gone" not in done.headline + done.detail


def test_the_same_kind_in_other_rows_says_so() -> None:
    other = finding("CIRCULAR_TRADING", "ev:EEEEEE:T:p001:r009", severity="CRITICAL")
    rows = {"ev:EEEEEE:T:p001:r009": Row("OWN", date(2025, 8, 1), "KAVYA", 100, "DEBIT")}
    done = compare(run(1, CIRCLE, rows=ROW), run(2, other, rows=rows))
    (row,) = [r for r in done.rows if r.state == "SAME"]
    assert done.result == "SAME" and row.now.endswith("Now in other rows.")
    # the same payments in a new file have new numbers, and are the same rows
    moved = {"ev:EEEEEE:T:p001:r009": ROW["ev:AAAAAA:T:p001:r001"]}
    (row,) = [r for r in compare(run(1, CIRCLE, rows=ROW), run(2, other, rows=moved)).rows if r.state == "SAME"]  # fmt: skip
    assert "other rows" not in row.now


def test_the_figures_that_differ_and_only_those() -> None:
    old = run(1, rules=(rule("POL-DSCR-001"),), grade="C", points=60, amount=150_000_000, cover="1.10")  # fmt: skip
    done = compare(old, run(2, rules=(rule("POL-DSCR-001", "PASS", seen="1.40"),)))
    rows = {r.name: (r.before, r.now) for r in done.rows}
    assert rows["Grade"] == ("C, 60 of 100 points", "A, 90 of 100 points")
    assert rows["Loan"] == ("₹15,00,000", "₹20,00,000")
    assert rows["Cash covers the debts"] == ("1.1 times", "1.4 times")
    assert rows["Rules that did not pass"] == ("Cover after the loan", "None")
    assert "EMI" in rows and done.result == "GONE"


def test_two_equal_runs() -> None:
    done = compare(run(1), run(2))
    assert (done.result, done.headline, done.rows) == ("NONE", "Nothing important changed.", ())


def test_no_code_word_reaches_the_officer() -> None:
    done = compare(run(1, CIRCLE, finding("BALANCE_BREAK"), rows=ROW), run(2, finding("GST_BANK_MISMATCH")))  # fmt: skip
    every = " ".join([done.headline, done.detail, *(f"{r.name} {r.before} {r.now}" for r in done.rows)])  # fmt: skip
    assert not any(c in every for c in ("_", "ev:", "POL-", "None of"))
