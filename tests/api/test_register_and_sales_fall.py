"""The register and the falling-sales sum on the demo businesses, analysed by the real worker. Synthetic data."""

from __future__ import annotations

import json
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _simulate_worker,
    h,  # noqa: F401
)
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.assistant.cards import money

pytestmark = pytest.mark.unit


def _get(h: StoreHarness, path: str) -> Any:  # noqa: F811
    return h.client.get(path, headers=h.headers("officer1"))


def _plan(h: StoreHarness, case_id: str, amount: int, fall: int) -> dict[str, Any]:  # noqa: F811
    path = f"/api/v1/insight/cases/{case_id}/plan"
    resp = _get(h, f"{path}?amount_paise={amount}&months=36&sales_fall_pct={fall}")
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_an_approved_loan_is_the_only_entry_and_the_seals_fit(h: StoreHarness) -> None:  # noqa: F811
    good = _complete_with_the_real_worker(h, build_scenario_a, "A")
    bad = _complete_with_the_real_worker(h, build_scenario_b, "B")
    packets = {c: _get(h, f"{CASES}/{c}/review").json() for c in (good, bad)}
    for case_id, kind in ((good, "APPROVE"), (bad, "REJECT")):
        done = h.client.post(
            f"{CASES}/{case_id}/decision",
            json=_decision_body(packets[case_id], kind, "SYNTHETIC reason"),
            headers=h.headers("officer1"),
        )
        assert done.status_code == 200, done.text
    (entry,) = _get(h, "/api/v1/sanctions").json()["items"]
    loan = packets[good]["proposal"]
    assert entry["case_id"] == good and entry["fits"] is True
    assert (entry["amount_paise"], entry["emi_paise"], entry["rate_bp"], entry["months"]) == (
        loan["amount_paise"],
        loan["emi_paise"],
        loan["rate_bp"],
        loan["tenure_months"],
    )


def test_the_breaking_point_of_a_healthy_business(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    packet = _get(h, f"{CASES}/{case_id}/review").json()
    amount = packet["proposal"]["amount_paise"]
    today = _plan(h, case_id, amount, 0)
    until = today["sales"]["holds_until_pct"]
    assert today["sales"]["lost_paise"] == 0 and today["sales"]["holds"] is True
    assert _plan(h, case_id, amount, until)["sales"]["holds"] is True
    assert _plan(h, case_id, amount, until + 1)["sales"]["holds"] is False
    assert _plan(h, case_id, amount // 2, 0)["sales"]["holds_until_pct"] > until
    assert (
        today["sales"]["strict_until_pct"] is None
    )  # this made-up bank shows less sales than free cash


def test_money_in_a_circle_is_not_sales(h: StoreHarness) -> None:  # noqa: F811
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    packet = _get(h, f"{CASES}/{case_id}/review").json()
    stored = {m["code"]: m["value_text"] for m in packet["metrics"]}
    sales = _plan(h, case_id, 20_00_000_00, 10)["sales"]
    assert sales["month_paise"] < int(stored["AVG_MONTHLY_TURNOVER"])
    assert sales["holds_until_pct"] == 5
    # the Challenger asks for 10% less free cash: the slider at 10% gives the very same cover
    said = [json.loads(r[0]) for r in h.conn.execute("SELECT payload_json FROM messages WHERE case_id = ?", (case_id,))]  # fmt: skip
    (told,) = (m["text"] for m in said if m["code"] == "STRESS_COVER_ANSWER")
    assert f"after this loan is {sales['cover_text']}." in told


def test_without_the_yearly_cash_there_is_nothing_to_test(h: StoreHarness) -> None:  # noqa: F811
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id)  # this stand-in stores no yearly free cash
    resp = _get(h, f"/api/v1/insight/cases/{case_id}/plan?amount_paise=100000000&months=36")
    assert resp.status_code == 409


@pytest.mark.parametrize("fall", [-5, 51])
def test_the_fall_stays_between_zero_and_half(h: StoreHarness, fall: int) -> None:  # noqa: F811
    path = f"/api/v1/insight/cases/ANY/plan?amount_paise=100000000&months=36&sales_fall_pct={fall}"
    assert _get(h, path).status_code == 422


def test_sarathi_reads_the_desk_and_the_register(h: StoreHarness) -> None:  # noqa: F811
    _complete_with_the_real_worker(h, build_scenario_a, "A")
    desk = _get(h, "/api/v1/engine/desk").json()

    def ask(question: str) -> dict[str, Any]:
        resp = h.client.post("/api/v1/insight/questions", json={"question": question}, headers=h.headers("officer1"))  # fmt: skip
        assert resp.status_code == 200, resp.text
        line: dict[str, Any] = resp.json()["lines"][0]
        return line

    first = desk["waiting"][0]
    told = ask("who should I call first today")
    assert told["link"] == f"/cases/{first['case_id']}"
    assert told["text"].startswith(f"Call {first['name']} first.") and first["waited"] in told["text"]  # fmt: skip
    assert money(desk["asked_paise"]) in ask("total amount asked by all")["text"]
    assert ask("how many loans did we approve")["text"] == "No loan is approved yet."
