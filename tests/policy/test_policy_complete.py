"""K1: the Policy step stores a result for every rule of the bundle, whatever is missing.

A missing paper means a missing fact; the rule must then be UNKNOWN (or FAIL for a SOFT rule that
says so), never left out. The two passes together must cover all rules; after pass 1 alone the
stored set is exactly the PRE_STRUCTURING rules, so a caller can see it is not yet complete.
"""

from __future__ import annotations

import sqlite3

import pytest
from tests.orchestrator.conftest import FakeClock
from tests.policy.test_policy_agent import _bundle, _setup, _stored
from tests.policy.test_policy_pass2 import (  # noqa: F401  (fixtures)
    _pass1_then_proposal,
    clock,
    conn,
)

from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.enums import AgentStatus
from saakshya.kernel.policy import required_rule_ids
from saakshya.kernel.policy.schema import PolicyStage

pytestmark = pytest.mark.unit

BUNDLE = _bundle()
PRE_IDS = required_rule_ids(BUNDLE, PolicyStage.PRE_STRUCTURING)
ALL_IDS = required_rule_ids(BUNDLE)
PRE_FACTS = sorted({r.fact_code for r in BUNDLE.rules if r.stage is PolicyStage.PRE_STRUCTURING})
VALID = {"PASS", "FAIL", "UNKNOWN"}


def test_the_helper_lists_the_shipped_rules() -> None:
    assert len(ALL_IDS) == 15 and len(PRE_IDS) == 12
    assert list(ALL_IDS) == sorted(ALL_IDS) and len(set(ALL_IDS)) == 15
    assert set(ALL_IDS) - set(PRE_IDS) == {"POL-AMT-001", "POL-TEN-001", "POL-DSCR-001"}
    assert required_rule_ids(BUNDLE, PolicyStage.PROPOSAL) == tuple(sorted(
        set(ALL_IDS) - set(PRE_IDS)
    ))


def _drop(monkeypatch: pytest.MonkeyPatch, codes: set[str]) -> None:
    """Make the fact builder return no value for these fact codes, as a missing paper does."""
    real = policy_agent.build_pre_structuring_facts

    def build(*args: object, **kw: object) -> tuple[dict[str, object], dict[str, tuple[str, ...]]]:
        facts, ev = real(*args, **kw)  # type: ignore[arg-type]
        return {k: v for k, v in facts.items() if k not in codes}, ev

    monkeypatch.setattr(policy_agent, "build_pre_structuring_facts", build)


@pytest.mark.parametrize("fact", PRE_FACTS)
def test_pass_1_stores_every_rule_when_one_fact_is_missing(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    fact: str,
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    _drop(monkeypatch, {fact})
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.OK
    stored = _stored(conn, inp.case_id)
    assert tuple(sorted(stored)) == PRE_IDS
    assert {v[0] for v in stored.values()} <= VALID
    for rule in BUNDLE.rules:
        if rule.fact_code == fact and rule.stage is PolicyStage.PRE_STRUCTURING:
            assert stored[rule.rule_id][0] != "PASS", rule.rule_id  # a missing fact never passes


def test_pass_1_stores_every_rule_when_every_fact_is_missing(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    _drop(monkeypatch, set(PRE_FACTS))
    policy_agent.make_run(_bundle())(ctx, inp)
    stored = _stored(conn, inp.case_id)
    assert tuple(sorted(stored)) == PRE_IDS
    assert all(v[0] != "PASS" for v in stored.values())
    for rule in BUNDLE.rules:
        if rule.kind.value == "HARD" and rule.stage is PolicyStage.PRE_STRUCTURING:
            assert stored[rule.rule_id][0] == "UNKNOWN"  # blocks, is not skipped


def test_the_two_passes_together_cover_all_rules(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
) -> None:
    ctx, inp, _ = _pass1_then_proposal(conn, clock)
    assert tuple(sorted(_stored(conn, inp.case_id))) == PRE_IDS  # after pass 1: not complete
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.OK
    stored = _stored(conn, inp.case_id)
    assert tuple(sorted(stored)) == ALL_IDS
    assert {v[0] for v in stored.values()} <= VALID


def test_pass_2_with_no_proforma_metric_still_has_all_rules(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
) -> None:
    ctx, inp, _ = _pass1_then_proposal(conn, clock)  # no DSCR_PROFORMA written
    policy_agent.make_run(_bundle())(ctx, inp)
    stored = _stored(conn, inp.case_id)
    assert tuple(sorted(stored)) == ALL_IDS
    assert stored["POL-DSCR-001"][0] == "UNKNOWN"


def test_a_fact_builder_that_raises_fails_the_run_and_adds_nothing(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, inp, _ = _pass1_then_proposal(conn, clock)
    before = _stored(conn, inp.case_id)

    def boom(*args: object, **kw: object) -> None:
        raise ValueError("secret value 123")

    monkeypatch.setattr(policy_agent, "build_proposal_facts", boom)
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.FAILED
    assert out.errors[0].message == "ValueError"  # class name only, no values
    after = _stored(conn, inp.case_id)
    assert after == before and tuple(sorted(after)) == PRE_IDS  # visibly incomplete, not padded


def test_a_fact_builder_that_raises_in_pass_1_stores_nothing(
    conn: sqlite3.Connection,  # noqa: F811
    clock: FakeClock,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx, inp, _ = _setup(conn, clock)

    def boom(*args: object, **kw: object) -> None:
        raise RuntimeError("x")

    monkeypatch.setattr(policy_agent, "build_pre_structuring_facts", boom)
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.FAILED
    assert _stored(conn, inp.case_id) == {}  # all or nothing for a stage
