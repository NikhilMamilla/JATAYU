"""GET /api/v1/insight/cases/{case_id}/trade-context (night build S3). On the real store. Synthetic data only.

Scenario B's values are worked out by hand from its docstring: A pays B Rs 50,000 on 10 Apr 2025 and receives
Rs 50,000 from C on 20 May 2025; A's statement has no other row with B or C.
"""

from __future__ import annotations

import ast
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_lifecycle_services import StoreHarness
from tests.api.test_real_worker import _complete_with_the_real_worker
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.api.trade_context_view import NOTE, trade_context_view
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import bank_statements, findings, objections, risk_assessments

pytestmark = pytest.mark.unit
URL = "/api/v1/insight/cases/{}/trade-context"
REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _a_row(conn: sqlite3.Connection, case_id: str, when: date, direction: str) -> str:
    """The applicant's one row of that date and direction for Rs 50,000."""
    (stmt,) = [
        s
        for s in bank_statements.list_bank_statements(conn, case_id, 1)
        if s.holder_role == "APPLICANT"
    ]
    (row,) = [
        t
        for t in stmt.transactions
        if t.txn_date == when and t.direction == direction and t.amount_paise == 5_000_000
    ]
    return row.ev_id


def test_scenario_b_through_the_api_gives_the_hand_worked_figures(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    out_b = _a_row(h.conn, case_id, date(2025, 4, 10), "DR")
    in_c = _a_row(h.conn, case_id, date(2025, 5, 20), "CR")
    (circle_finding,) = [
        f for f in findings.list_findings(h.conn, case_id, 1) if f.code == "CIRCULAR_TRADING"
    ]

    resp = h.client.get(URL.format(case_id), headers=h.headers("analyst1"))
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["case_id"] == case_id and body["run_no"] == 1 and body["note"] == NOTE
    (circle,) = body["circles"]
    assert circle["finding_id"] == circle_finding.finding_id
    b, c = circle["parties"]

    pay_b = {"amount_paise": 5_000_000, "date": "2025-04-10", "ev_id": out_b}
    assert b == {
        "label": "SYN-PARTY-B_circular-B",
        "paid_out": {"count": 1, "total_paise": 5_000_000, "ev_ids": [out_b]},
        "paid_in": {"count": 0, "total_paise": 0, "ev_ids": []},
        "first": pay_b,
        "last": pay_b,
        "months_any": {"months": ["2025-04"], "ev_ids": [out_b]},
        "months_both": {"months": [], "ev_ids": []},
        "smallest": pay_b,
        "middle": pay_b,
        "largest": pay_b,
    }
    pay_c = {"amount_paise": 5_000_000, "date": "2025-05-20", "ev_id": in_c}
    assert c == {
        "label": "SYN-PARTY-B_circular-C",
        "paid_out": {"count": 0, "total_paise": 0, "ev_ids": []},
        "paid_in": {"count": 1, "total_paise": 5_000_000, "ev_ids": [in_c]},
        "first": pay_c,
        "last": pay_c,
        "months_any": {"months": ["2025-05"], "ev_ids": [in_c]},
        "months_both": {"months": [], "ev_ids": []},
        "smallest": pay_c,
        "middle": pay_c,
        "largest": pay_c,
    }

    # Every evidence id it cites opens through the existing evidence endpoint of the same case.
    ev = h.client.get(f"/api/v1/cases/{case_id}/evidence/{out_b}", headers=h.headers("analyst1"))
    assert ev.status_code == 200, ev.text


def test_every_signed_in_role_may_read_it_and_nobody_else(h: StoreHarness) -> None:
    case_id = h.create_case()
    for user in ("officer1", "analyst1", "admin1"):
        resp = h.client.get(URL.format(case_id), headers=h.headers(user))
        assert resp.status_code == 200, (user, resp.text)
        assert resp.json() == {"case_id": case_id, "run_no": None, "circles": [], "note": NOTE}
    assert h.client.get(URL.format(case_id)).status_code == 401


def test_an_unknown_case_is_404(h: StoreHarness) -> None:
    resp = h.client.get(URL.format("CASE-NOSUCHCASE"), headers=h.headers("officer1"))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "E-API-005"


def test_a_case_without_a_circle_gives_an_empty_list(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    resp = h.client.get(URL.format(case_id), headers=h.headers("officer1"))
    assert resp.status_code == 200
    assert resp.json()["run_no"] == 1 and resp.json()["circles"] == []


# ---------------------------------------------------------------- it changes nothing


def _run_b(block_the_feature: bool, monkeypatch: pytest.MonkeyPatch) -> tuple[bytes, str]:
    """Scenario B through the real graph on a fresh database. With `block_the_feature` both modules of this
    feature cannot be imported, so nothing in the run can use them."""
    with monkeypatch.context() as patch:
        if block_the_feature:
            for name in ("saakshya.kernel.recon.trade_context", "saakshya.api.trade_context_view"):
                patch.setitem(sys.modules, name, None)
        conn = connect_and_migrate(":memory:")
        try:
            clock = FakeClock()
            bundle, _ = build_scenario_b(1)
            case_id = seed_case_from_bundle(conn, clock, bundle)
            lifecycle.start_run(conn, clock, case_id, request_id="req-1")
            graph.run_once(
                conn,
                clock,
                case_id=case_id,
                run_no=1,
                run_id=f"RUN-{case_id}-0001",
                correlation_id="c",
            )
            if not block_the_feature:
                view = trade_context_view(conn, case_id)
                assert view is not None and len(view.circles) == 1
            return _stored(conn, case_id), case_id
        finally:
            conn.close()


def _stored(conn: sqlite3.Connection, case_id: str) -> bytes:
    """Findings, objections and the grade exactly as stored, as bytes."""
    risk = risk_assessments.get_risk_assessment(conn, case_id, 1)
    assert risk is not None
    parts = [f.model_dump_json() for f in findings.list_findings(conn, case_id, 1)]
    parts += [o.model_dump_json() for o in objections.list_objections(conn, case_id, 1)]
    parts.append(risk.model_dump_json())
    return "\n".join(parts).encode()


def test_findings_objections_and_grade_are_byte_for_byte_the_same_with_and_without_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    without, case_a = _run_b(True, monkeypatch)
    with_it, case_b = _run_b(False, monkeypatch)
    assert case_a == case_b
    assert b"CIRCULAR_TRADING" in with_it
    assert with_it == without


def test_reading_it_writes_nothing(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    before = _stored(h.conn, case_id)
    changes = h.conn.total_changes
    view = trade_context_view(h.conn, case_id)
    assert view is not None and len(view.circles) == 1
    assert h.conn.total_changes == changes
    assert _stored(h.conn, case_id) == before


def test_no_agent_orchestrator_policy_or_store_module_imports_it() -> None:
    """Context only: the decision path never reads it."""
    feature = {"saakshya.kernel.recon.trade_context", "saakshya.api.trade_context_view"}
    for folder in ("agents", "orchestrator", "policy", "store", "kernel"):
        for path in (REPO_ROOT / "src" / "saakshya" / folder).rglob("*.py"):
            if path.name == "trade_context.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else [a.name for a in node.names]
                    if isinstance(node, ast.Import)
                    else []
                )
                assert not feature & set(names), path
