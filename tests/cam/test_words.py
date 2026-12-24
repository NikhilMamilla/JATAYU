"""Decision 94: the memo says what a code means, and never recommends a loan that nobody can approve."""

from __future__ import annotations

import re
import sqlite3

import pytest
from tests.cam.test_cam_agent import _run_graph
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.cam_writer.words import CONSTRAINTS, FINDINGS, OBJECTIONS, RULES, rule_values
from saakshya.agents.challenger.checklist import CHECKLIST_CODES
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit

CODE = re.compile(
    r"\b(?:POL-[A-Z]+-[0-9]+|CHK_[A-Z_]+|IS_TRUE|IS_FALSE|LTE|GTE|[A-Z]{3,}_[A-Z_]{3,})\b"
)


@pytest.mark.parametrize("name", ["A_clean", "B_circular", "C_hidden_instruction"])
def test_no_memo_sentence_shows_a_code(name: str) -> None:
    conn: sqlite3.Connection = connect_and_migrate(":memory:")
    case_id, _ = _run_graph(conn, FakeClock(), name)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    texts = [s.rendered_text for s in reader.cam_versions()[0].sentences]
    assert [t for t in texts if CODE.search(t)] == []
    recommends = [t for t in texts if "We recommend" in t]
    blocked = [t for t in texts if "this loan is blocked" in t]
    assert (len(recommends), len(blocked)) == ((0, 1) if name == "B_circular" else (1, 0))
    conn.close()


def test_every_rule_and_objection_code_has_words() -> None:
    assert set(RULES) == {r.rule_id for r in load_active_bundle().rules}
    assert set(OBJECTIONS) >= set(CHECKLIST_CODES)
    for words in (*FINDINGS.values(), *OBJECTIONS.values(), *CONSTRAINTS.values()):
        assert words.isascii() and "_" not in words


@pytest.mark.parametrize(
    ("rule", "observed", "limit", "expected"),
    [
        ("POL-FRD-001", "1", "EQ 0", ("1", "0")),
        ("POL-REC-001", "true", "IS_FALSE", ("No", "Yes")),
        ("POL-KYC-001", "false", "IS_TRUE", ("No", "Yes")),
        ("POL-CSH-001", "0.455", "LTE 0.40", ("45.5%", "40% or less")),
        ("POL-AMT-001", "600000000", "LTE 500000000", ("₹60,00,000.00", "₹50,00,000.00 or less")),
        ("POL-VIN-001", "12", "GTE 24", ("12 months", "24 months or more")),
        ("POL-SEC-001", "GAMBLING", "NOT_IN [A]", ("GAMBLING", "NOT_IN [A]")),
        ("POL-NEW-001", "7", "GTE 9", ("7", "9 or more")),
    ],
)
def test_rule_values_in_words(
    rule: str, observed: str, limit: str, expected: tuple[str, str]
) -> None:
    assert rule_values(rule, observed, limit) == expected
