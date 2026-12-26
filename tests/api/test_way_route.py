"""The way to a yes over the real API and the real worker: for the officer and the admin, refused for the analyst."""

from __future__ import annotations

from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_lifecycle_services import StoreHarness, h  # noqa: F401
from tests.api.test_real_worker import _complete_with_the_real_worker

pytestmark = pytest.mark.unit


def _way(h: StoreHarness, case_id: str, user: str = "officer1") -> Any:  # noqa: F811
    return h.client.get(f"/api/v1/insight/cases/{case_id}/way", headers=h.headers(user))


def test_a_clean_case_is_clear_and_the_analyst_is_refused(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    resp = _way(h, case_id)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["verdict"] in ("CLEAR", "ANSWERS") and "grade is" in body["then"]
    assert not [s for s in body["steps"] if s["kind"] in ("PAPER", "STUCK")]
    assert _way(h, case_id, "admin1").status_code == 200
    refused = _way(h, case_id, "analyst1")
    assert refused.status_code == 403 and "steps" not in refused.text
    assert _way(h, "CASE-NONE").status_code == 404


def test_a_circle_is_stuck(h: StoreHarness) -> None:  # noqa: F811
    body = _way(h, _complete_with_the_real_worker(h, build_scenario_b, "B")).json()
    assert body["verdict"] == "STUCK" and body["then"] is None
    assert body["steps"][0]["text"] == "The money went in a circle."
    assert body["steps"][0]["ev_ids"]


def test_a_case_without_papers_asks_for_them(h: StoreHarness) -> None:  # noqa: F811
    body = _way(h, h.create_case()).json()
    assert body["verdict"] == "PAPERS" and body["then"] == "Then the analysis can start."
    assert "The bank statement is missing." in [s["text"] for s in body["steps"]]
