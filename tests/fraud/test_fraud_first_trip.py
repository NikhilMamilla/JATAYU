"""Choosing which trip of a circle is shown first may change no money figure and nothing Cash-Flow receives."""

from __future__ import annotations

import pytest
from tests.recon.test_cycles_first_trip import _busy

from saakshya.agents.fraud import agent
from saakshya.kernel.recon import cycles

pytestmark = pytest.mark.unit
CASE = "CASE-HAND-01"


def test_only_the_days_the_spread_and_the_order_of_the_rows_differ(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    moved = 0
    for seed in range(15):
        inputs = agent.CaseInputs(_busy(seed, 3, 24), (), frozenset())
        after = agent.plan(inputs, CASE, 1)
        with monkeypatch.context() as patch:
            patch.setattr(cycles, "_show_closest", lambda cycle, limits, meter: cycle)
            before = agent.plan(inputs, CASE, 1)
        assert after.messages == before.messages  # the credits Cash-Flow is asked to leave out
        assert (after.ratio, after.missing) == (before.ratio, before.missing)
        for a, b in zip(after.findings, before.findings, strict=True):
            if a.code != "CIRCULAR_TRADING":
                assert a == b
                continue
            same = a.model_copy(
                update={
                    "summary": b.summary,
                    "ev_ids": b.ev_ids,
                    "params": {
                        **a.params,
                        "elapsed_days": b.params["elapsed_days"],
                        "amount_spread_bp": b.params["amount_spread_bp"],
                    },
                }
            )
            assert same == b  # the id, severity, parties and total are as before
            assert a.summary.split(" days ")[1] == b.summary.split(" days ")[1]  # the trips
            moved += a.ev_ids != b.ev_ids
    assert moved > 0
