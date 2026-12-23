"""`GET /engine`: the screen describes the same rules and score the worker decides with."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.test_lifecycle_services import StoreHarness

from saakshya.orchestrator import main

pytestmark = pytest.mark.unit
URL = "/api/v1/engine"


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def test_every_rule_and_factor_of_the_worker_is_shown(h: StoreHarness) -> None:
    body = h.client.get(URL, headers=h.headers("analyst1")).json()
    ready = main.prepare()
    score = ready.scorecard.loaded.scorecard
    assert {r["rule_id"]: r["rule_kind"] for r in body["rules"]} == {
        r.rule_id: r.kind.value for r in ready.bundle.rules
    }
    assert [[f["factor_code"] for f in c["factors"]] for c in body["cards"]] == [
        [f.id for f in card.factors] for card in (score.standard, score.thin_file)
    ]
    assert all(sum(f["max_points"] for f in c["factors"]) == 100 for c in body["cards"])
    assert body["rate_bps_by_grade"] == ready.bundle.pricing
    assert [c["cap_code"] for c in body["caps"]] == [k.code for k in score.knockouts]


def test_every_hard_rule_blocks_when_its_fact_is_unknown(h: StoreHarness) -> None:
    rules = h.client.get(URL, headers=h.headers("officer1")).json()["rules"]
    assert [
        r["rule_id"] for r in rules if r["rule_kind"] == "HARD" and not r["blocks_when_unknown"]
    ] == []


def test_it_needs_a_sign_in(h: StoreHarness) -> None:
    assert h.client.get(URL).status_code == 401


def test_files_the_worker_would_refuse_give_503(
    h: StoreHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse() -> None:
        raise main.StartupRefused(main.POLICY_INVALID)

    monkeypatch.setattr(main, "prepare", refuse)
    resp = h.client.get(URL, headers=h.headers("officer1"))
    assert resp.status_code == 503 and resp.json()["error"]["code"] == "E-SYS-002"
