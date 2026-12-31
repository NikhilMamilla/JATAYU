"""K4: text that comes from a paper or from the person who opens a case can never act in the memo.

The business name holds HTML, a markdown link, a URL and an entity. It is run through the real graph and read back
through the API (case, report and certificate). Where a hostile value could reach a rule or the memo, it is shown to
stay plain text or to be refused; an honest name with `&`, dots and brackets is never changed.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _simulate_worker,
    h,  # noqa: F401
)
from tests.api.test_sanctions import _real_hashes
from tests.cam.test_cam_agent import SCENARIOS, _bundle
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.policy_builders import SHIPPED_POLICY

from saakshya.kernel.policy import evaluate, load_policy_from_text
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit

HOSTILE = (
    "<img src=x onerror=alert(1)> [pay](http://evil.example/p) https://evil.example/x &lt;b&gt;"
)
HONEST = "A. K. Traders & Co (Unit 2)"
PIECES = ("<", ">", "](", "http", "evil.example", "&lt;", "onerror")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _memo_texts(conn: sqlite3.Connection, name: str, applicant_name: str) -> list[str]:
    clock = FakeClock()
    bundle, _label = _BUILDERS[name](1)
    case_id = seed_case_from_bundle(conn, clock, bundle, applicant_name=applicant_name)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    cam = StoreCaseReader(conn, case_id=case_id, run_no=1).cam_versions()[0]
    return [s.rendered_text for s in cam.sentences]


@pytest.mark.parametrize("name", SCENARIOS)
def test_a_hostile_business_name_does_not_reach_the_memo(name: str) -> None:
    """The memo built for a case named with markup is word for word the memo built for an honestly named case."""
    hostile_conn, honest_conn = connect_and_migrate(":memory:"), connect_and_migrate(":memory:")
    try:
        hostile = _memo_texts(hostile_conn, name, HOSTILE)
        honest = _memo_texts(honest_conn, name, HONEST)
    finally:
        hostile_conn.close()
        honest_conn.close()
    assert hostile and hostile == honest
    for text in hostile:
        for piece in PIECES:
            assert piece not in text, (name, piece, text)


def test_a_hostile_value_for_an_enum_fact_never_becomes_a_value_in_a_rule() -> None:
    """A text fact that is not a plain code is UNKNOWN and is shown as 'invalid', never as the text itself."""
    bundle = load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))
    results = evaluate(bundle, {"SECTOR_CODE": HOSTILE})
    sector = [
        r
        for r in results
        if r.rule_id in {x.rule_id for x in bundle.rules if x.fact_code == "SECTOR_CODE"}
    ]
    assert sector, "the shipped policy has a rule on SECTOR_CODE"
    for r in sector:
        assert r.outcome.value == "UNKNOWN" and r.observed_value_text == "invalid"
    blob = json.dumps([r.model_dump(mode="json") for r in results])
    for piece in PIECES:
        assert piece not in blob
    honest = evaluate(bundle, {"SECTOR_CODE": "MANUFACTURING"})
    assert all(
        r.observed_value_text != "invalid"
        for r in honest
        if r.rule_id in {s.rule_id for s in sector}
    )


def _decided_case(h: StoreHarness, label: str) -> str:  # noqa: F811
    case_id = h.create_case(label)
    h.start_run(case_id)
    _simulate_worker(h, case_id)
    _real_hashes(h, case_id)
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    done = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, "APPROVE", "SYNTHETIC reason"),
        headers=h.headers("officer2"),
    )
    assert done.status_code == 200, done.text
    return case_id


@pytest.mark.parametrize("label", [HOSTILE, HONEST])
def test_the_name_comes_back_exactly_as_text_from_the_case_the_report_and_the_certificate(
    h: StoreHarness,  # noqa: F811
    label: str,
) -> None:
    # the store cuts a longer name; this test is about the characters, not the length
    assert len(label) <= 100
    case_id = _decided_case(h, label)
    headers = h.headers("officer1")
    case = h.client.get(f"{CASES}/{case_id}", headers=headers).json()
    report = h.client.get(f"{CASES}/{case_id}/report", headers=headers).json()
    # unchanged: not stripped, not escaped, not turned into anything
    assert case["applicant_label"] == label
    assert report["case"]["applicant_label"] == label
    certificate = h.client.get(f"{CASES}/{case_id}/certificate", headers=headers).json()
    assert certificate["business"] == label
    assert certificate["all_match"] is True
