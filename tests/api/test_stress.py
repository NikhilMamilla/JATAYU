"""The stress endpoint: today and under stress through the API, on cases run by the real worker."""

from __future__ import annotations

from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _simulate_worker,
    h,  # noqa: F401
)
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.api.stress_view import COST_ASSUMPTION, NOTE, RATE_ASSUMPTION

pytestmark = pytest.mark.unit

STRESS = (
    "/api/v1/insight/cases/{}/stress?amount_paise={}&months={}&rate_change_bps={}&cost_rise_pct={}"
)


def _get(h: StoreHarness, path: str) -> Any:  # noqa: F811
    return h.client.get(path, headers=h.headers("officer1"))


def _stress(
    h: StoreHarness,  # noqa: F811
    case_id: str,
    amount: int,
    months: int,
    bps: int,
    pct: int,
) -> dict[str, Any]:
    resp = _get(h, STRESS.format(case_id, amount, months, bps, pct))
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_t_str_api_01_zero_stress_is_the_plan_of_today(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    loan = _get(h, f"{CASES}/{case_id}/review").json()["proposal"]
    amount, months = loan["amount_paise"], loan["tenure_months"]
    plan = _get(
        h, f"/api/v1/insight/cases/{case_id}/plan?amount_paise={amount}&months={months}"
    ).json()
    done = _stress(h, case_id, amount, months, 0, 0)
    assert done["stressed"] == done["today"]
    today = done["today"]
    assert (today["rate_bps"], today["emi_paise"], today["cover_text"], today["fits_cover"]) == (
        plan["rate_bps"],
        plan["emi_paise"],
        plan["cover_text"],
        plan["fits_cover"],
    )
    assert today["largest_paise"] == plan["largest_paise"]
    assert done["extra_cost_paise"] == 0 and done["failing"] == []
    assert done["note"] == NOTE and done["assumptions"][0] == RATE_ASSUMPTION


def test_t_str_api_02_stress_at_the_largest_loan_names_the_cover_rule(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    months = _get(h, f"{CASES}/{case_id}/review").json()["proposal"]["tenure_months"]
    largest = _stress(h, case_id, 10_000_00, months, 0, 0)["today"]["largest_paise"]
    done = _stress(h, case_id, largest, months, 600, 30)
    assert done["today"]["fits_cover"] is True and done["stressed"]["fits_cover"] is False
    assert done["stressed"]["rate_bps"] == done["today"]["rate_bps"] + 600
    assert done["stressed"]["largest_paise"] < largest
    (rule,) = done["failing"]
    assert rule["rule_id"] == "POL-DSCR-001" and rule["fails_today"] is False
    assert rule["needed"].endswith(done["cover_needed"]) and rule["reason"]
    if done["costs_paise"] is not None:
        assert done["assumptions"][1] == COST_ASSUMPTION
        assert done["extra_cost_paise"] == -(-done["costs_paise"] * 30 // 100)


def test_t_str_api_03_an_amount_over_the_cap_fails_today_too(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    done = _stress(h, case_id, 60_00_000_00, 36, 0, 0)
    assert any(r["rule_id"] == "POL-AMT-001" and r["fails_today"] for r in done["failing"])


def test_t_str_api_04_asking_changes_nothing_in_the_case(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    before = _get(h, f"{CASES}/{case_id}/review").json()
    audit = h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    loan = before["proposal"]
    for bps, pct in ((0, 0), (300, 10), (600, 30)):
        _stress(h, case_id, loan["amount_paise"], loan["tenure_months"], bps, pct)
    assert _get(h, f"{CASES}/{case_id}/review").json() == before
    rows = h.conn.execute("SELECT action FROM audit_log ORDER BY rowid").fetchall()
    # each request of the harness logs in first; nothing else is written
    assert [r[0] for r in rows[audit:] if not r[0].startswith("AUTH_LOGIN_")] == []


def test_t_str_api_05_without_the_yearly_cash_there_is_nothing_to_test(h: StoreHarness) -> None:  # noqa: F811
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id)  # this stand-in stores no yearly free cash
    assert _get(h, STRESS.format(case_id, 10_00_000_00, 36, 100, 5)).status_code == 409


@pytest.mark.parametrize(("bps", "pct"), [(-1, 0), (601, 0), (0, -1), (0, 31)])
def test_t_str_api_06_values_stay_in_range(h: StoreHarness, bps: int, pct: int) -> None:  # noqa: F811
    assert _get(h, STRESS.format("ANY", 10_00_000_00, 36, bps, pct)).status_code == 422


def test_t_str_api_07_unknown_case_and_no_token(h: StoreHarness) -> None:  # noqa: F811
    path = STRESS.format("CASE-NOSUCHCASE", 10_00_000_00, 36, 0, 0)
    assert _get(h, path).status_code == 404
    assert h.client.get(path).status_code == 401
