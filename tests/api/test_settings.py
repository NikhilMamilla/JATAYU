"""The Settings page: for the admin only, read only, and never a word of the mail settings."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.test_lifecycle_services import StoreHarness, _simulate_worker, h  # noqa: F401
from tests.api.test_mailer import TO, WORD, secrets

from saakshya.api.mailer import Mailer
from saakshya.contracts.enums import RuleKind
from saakshya.contracts.policy import PolicyResult
from saakshya.orchestrator import main

pytestmark = pytest.mark.unit
MAIL, LIMITS = "/api/v1/settings/mail", "/api/v1/settings/limits"


def _result(rule_id: str, value: str, kind: RuleKind) -> PolicyResult:
    return PolicyResult(
        rule_id=rule_id,
        outcome="PASS",
        kind=kind,
        value_shown=value,
        threshold_shown="x",
        reason_code="PASS",
        clause_ref="POL-5.1",
        stage="PROPOSAL",
    )


def _case(h: StoreHarness, cover: str, payer: str) -> str:  # noqa: F811
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(
        h,
        case_id,
        policy=(
            _result("POL-DSCR-001", cover, RuleKind.HARD),
            _result("POL-CON-001", payer, RuleKind.SOFT),
        ),
    )
    return case_id


@pytest.mark.parametrize("path", [MAIL, LIMITS])
@pytest.mark.parametrize(("user", "status"), [("officer1", 403), ("analyst1", 403), (None, 401)])
def test_only_the_admin_reads_it(
    h: StoreHarness,  # noqa: F811
    path: str,
    user: str | None,
    status: int,
) -> None:
    resp = h.client.get(path, headers=h.headers(user) if user else {})
    assert resp.status_code == status


def test_the_mail_status_is_yes_or_no_and_nothing_else(h: StoreHarness, tmp_path: Path) -> None:  # noqa: F811
    state = h.client.app.state  # type: ignore[attr-defined]
    state.mailer = Mailer(None)
    assert h.client.get(MAIL, headers=h.headers("admin1")).json() == {"set_up": False}
    state.mailer = Mailer(secrets(tmp_path, 2525))
    resp = h.client.get(MAIL, headers=h.headers("admin1"))
    assert resp.json() == {"set_up": True}
    assert TO not in resp.text and WORD not in resp.text


def test_a_stricter_limit_names_the_cases_that_would_newly_fail(h: StoreHarness) -> None:  # noqa: F811
    low = _case(h, "1.3188", "0.3334")
    high = _case(h, "1.4433", "unknown")
    failing_now = _case(h, "1.1", "0.62")
    limits = {r.rule_id: r.threshold for r in main.prepare().bundle.rules}
    cover, payer = h.client.get(LIMITS, headers=h.headers("admin1")).json()["rules"]

    assert (cover["rule_id"], cover["cases"]) == ("POL-DSCR-001", 3)
    assert cover["tries"][0] == {
        "threshold_text": f"GTE {limits['POL-DSCR-001']}",
        "newly_failing": [],
    }
    named = [{c["case_id"] for c in t["newly_failing"]} for t in cover["tries"]]
    assert named == [set(), set(), {low}, {low}]  # 1.25, 1.30, 1.35, 1.40
    assert not any({high, failing_now} & n for n in named)

    assert (payer["rule_id"], payer["cases"]) == ("POL-CON-001", 2)  # no figure is not a failure
    assert [{c["case_id"] for c in t["newly_failing"]} for t in payer["tries"]] == [
        set(), set(), {low}, {low}
    ]  # fmt: skip


def test_trying_a_limit_changes_nothing(h: StoreHarness) -> None:  # noqa: F811
    _case(h, "1.3188", "0.3334")
    headers = h.headers("admin1")
    before = list(h.conn.iterdump())  # after the sign-in, which is audited
    assert h.client.get(LIMITS, headers=headers).status_code == 200
    assert list(h.conn.iterdump()) == before
