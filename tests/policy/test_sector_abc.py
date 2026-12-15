"""T-POL-110: the shipped policy on scenarios A, B and C as generated. `SECTOR_CODE` is read from the
Udyam record's NIC 2008 code, cites that code's evidence id, and POL-SEC-001 passes on all three.

The codes are the generator's (10611 flour milling, 25910 and 25920 metal products); the shipped
sector map sends their two-digit divisions 10 and 25 to MANUFACTURING and blocks only class 2520
(weapons), so 25920 is not caught by the 2520 prefix."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import date

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.kernel.policy import evaluate
from saakshya.kernel.policy.schema import Outcome, PolicyStage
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


@pytest.mark.parametrize(
    ("builder", "nic"),
    [(build_scenario_a, "10611"), (build_scenario_b, "25910"), (build_scenario_c, "25920")],
    ids=["A", "B", "C"],
)
def test_t_pol_110_sector_code_comes_from_the_udyam_nic_evidence_and_the_rule_passes(
    conn: sqlite3.Connection, builder: object, nic: str
) -> None:
    bundle, _label = builder(1)  # type: ignore[operator]
    case_id = seed_case_from_bundle(conn, FakeClock(), bundle)
    policy = _bundle()
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    (udyam,) = reader.udyam_records()
    assert udyam.nic_code == nic
    nic_ev = udyam.field_ev_ids["nic_code"]
    facts, ev = build_pre_structuring_facts(
        reader, case_id, 1, date(2026, 12, 2), sector_map=policy.sector_map
    )
    assert facts["SECTOR_CODE"] == "MANUFACTURING"
    assert ev["SECTOR_CODE"] == (nic_ev,)
    result = next(
        r
        for r in evaluate(policy, facts, ev, PolicyStage.PRE_STRUCTURING)
        if r.rule_id == "POL-SEC-001"
    )
    assert result.outcome is Outcome.PASS
    assert nic_ev in result.input_ev_ids
