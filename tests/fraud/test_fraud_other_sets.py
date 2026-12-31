"""The CIRCULAR_TRADING finding carries whether other payments also fit, and nothing else of the run changes."""

from __future__ import annotations

import pytest
from tests.recon.test_cycles import case
from tests.recon.test_cycles_first_trip import _busy
from tests.recon.test_cycles_other_sets import ALSO_FITS, ONE

from saakshya.agents.fraud import agent
from saakshya.contracts.findings import Finding
from saakshya.contracts.parsed import BankStatement
from saakshya.kernel.recon import cycles

pytestmark = pytest.mark.unit
CASE = "CASE-HAND-01"
NEW = ("other_sets_fit", "other_sets_count")


def _circle(statements: tuple[BankStatement, ...]) -> Finding:
    built = agent.plan(agent.CaseInputs(statements, (), frozenset()), CASE, 1)
    (found,) = [f for f in built.findings if f.code == "CIRCULAR_TRADING"]
    return found


def _new(finding: Finding) -> dict[str, object]:
    return {k: finding.params[k] for k in NEW if k in finding.params}


def test_one_set_says_that_none_other_fits_and_two_say_that_one_does() -> None:
    assert _new(_circle(case(ONE))) == {"other_sets_fit": False, "other_sets_count": 0}
    two = _circle(case([*ONE, ALSO_FITS]))
    assert _new(two) == {"other_sets_fit": True, "other_sets_count": 1}


def test_cut_short_the_finding_carries_no_number(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cycles, "OTHERS_MAX_OPS", 1)
    assert _new(_circle(case(ONE))) == {}


def test_every_other_part_of_the_run_is_as_before(monkeypatch: pytest.MonkeyPatch) -> None:
    told = 0
    for seed in range(10):
        inputs = agent.CaseInputs(_busy(seed, 3, 24), (), frozenset())
        after = agent.plan(inputs, CASE, 1)
        with monkeypatch.context() as patch:
            patch.setattr(cycles, "_other_sets", lambda cycle, graph, limits, meter: cycle)
            before = agent.plan(inputs, CASE, 1)
        assert after.messages == before.messages  # the credits Cash-Flow is asked to leave out
        assert (after.ratio, after.missing) == (before.ratio, before.missing)
        for a, b in zip(after.findings, before.findings, strict=True):
            told += bool(_new(a))
            params = {k: v for k, v in a.params.items() if k not in NEW}
            assert a.model_copy(update={"params": params}) == b
    assert told > 0
