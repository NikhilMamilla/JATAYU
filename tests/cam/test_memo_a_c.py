"""T-CAM-160..: what the A and C memos say, through the real graph (seed 1), after the generator
names the payers (#287). Three LOW `POSSIBLE_SAME_PARTY` findings reach the memo as three sentences;
the memo no longer says that no fraud signals were raised; the inflow-concentration limitation is
present; the rule count says all rules passed. If the generator or the Fraud agent changes these, the
memo and DEMO_SCRIPT wording must be checked again."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator

import pytest
from tests.cam.test_cam_agent import _run_graph
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.cam_writer.writer import INFLOW_LIMITATION
from saakshya.contracts.enums import Severity
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


SAME_PARTY = (
    "The fraud checks found payer names that may be the same party. "
    "It rests on 2 rows, which can be opened here."
)


@pytest.mark.parametrize("name", ["A_clean", "C_hidden_instruction"])
def test_t_cam_160_a_and_c_memos_state_three_low_same_party_findings_and_no_clean_bill(
    conn: sqlite3.Connection, name: str
) -> None:
    case_id, _ = _run_graph(conn, FakeClock(), name)
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    same_party = [f for f in reader.findings() if f.code == "POSSIBLE_SAME_PARTY"]
    assert len(same_party) == 3 and {f.severity for f in same_party} == {Severity.LOW}
    assert all(len(f.ev_ids) == 2 for f in same_party)
    cam = reader.cam_versions()[0]
    texts = [s.rendered_text for s in cam.sentences]
    assert texts.count(SAME_PARTY) == 3
    assert not any("No fraud signals" in t for t in texts)
    assert "15 of 15 policy rules passed." in texts
    assert INFLOW_LIMITATION in cam.limitations
    assert reader.objections() == ()  # LOW findings raise no objection
