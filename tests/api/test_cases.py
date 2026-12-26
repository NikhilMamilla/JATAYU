"""T-API tests for cases: list, detail, review packet, create, start run, idempotency."""

from __future__ import annotations

import uuid

import pytest
from tests.api.helpers import Harness

from saakshya.api.schemas import AuditAction
from saakshya.contracts.money import format_inr

CASES = "/api/v1/cases"


@pytest.fixture
def h() -> Harness:
    return Harness()


def _err(resp: object) -> dict[str, object]:
    return dict(resp.json()["error"])  # type: ignore[attr-defined]


def test_t_api_137_case_c_says_dev_only_on_screen_and_the_other_demo_cases_do_not(
    h: Harness,
) -> None:
    """Hardening item 40: the hidden-text objection of CASE-C001 is hand-built demo data, not detection, and the text
    the officer reads says so. The demo cases A and B carry no such label."""
    headers = h.as_user("officer1")
    label = (
        "DEV ONLY: demo case. This hidden-text objection is hand-built and not produced by the "
        "detection pipeline."
    )
    packet = h.client.get(f"{CASES}/CASE-C001/review", headers=headers).json()
    (objection,) = packet["objections"]
    assert objection["text"].startswith(label)
    assert "<script>alert(1)</script>" in objection["text"]  # still shown verbatim, as plain text
    (finding,) = packet["findings"]
    assert finding["text"].startswith(label)
    assert label in packet["cam"]["limitations"]
    memo = [sentence["text"] for sentence in packet["cam"]["sentences"]]
    assert (
        "DEV ONLY: this demo case contains a hand-written hidden-text example; no detection ran on it."
        in memo
    )
    assert not any("was found" in text for text in memo)  # the memo claims no detection either
    for case_id in ("CASE-A001", "CASE-B001"):
        assert "DEV ONLY" not in h.client.get(f"{CASES}/{case_id}/review", headers=headers).text


def test_t_api_30_every_data_route_requires_a_token(h: Harness) -> None:
    public = {"/api/v1/health", "/api/v1/ready", "/api/v1/auth/login"}
    for path, methods in h.client.get("/openapi.json").json()["paths"].items():
        if path in public:
            continue
        concrete = path.replace("{case_id}", "CASE-A001").replace("{objection_id}", "CASE-A001-O1")
        for method in methods:
            resp = h.client.request(method.upper(), concrete, json={})
            assert resp.status_code == 401, (method, path, resp.text)
            assert _err(resp)["code"] == "E-AUTH-004"


def test_t_api_31_list_returns_the_three_synthetic_cases(h: Harness) -> None:
    resp = h.client.get(CASES, headers=h.bearer(h.login("analyst1")))
    assert resp.status_code == 200
    body = resp.json()
    assert [c["case_id"] for c in body["items"]] == ["CASE-A001", "CASE-B001", "CASE-C001"]
    assert body["total"] == 3
    assert body["synthetic"] is True
    assert all(c["synthetic"] for c in body["items"])
    assert all(
        isinstance(c["requested_amount_paise"], int) for c in body["items"]
    )  # DEV demo cases


def test_t_api_32_list_filter_and_pagination(h: Harness) -> None:
    headers = h.bearer(h.login("analyst1"))
    assert h.client.get(CASES, params={"status": "DRAFT"}, headers=headers).json()["total"] == 0
    page2 = h.client.get(CASES, params={"page": 2, "page_size": 2}, headers=headers).json()
    assert [c["case_id"] for c in page2["items"]] == ["CASE-C001"]
    assert h.client.get(CASES, params={"page": 9}, headers=headers).json()["items"] == []


@pytest.mark.parametrize(
    "params", [{"page_size": 101}, {"page": 0}, {"status": "PAID"}, {"page_size": "ten"}]
)
def test_t_api_33_bad_list_params(h: Harness, params: dict[str, object]) -> None:
    resp = h.client.get(CASES, params=params, headers=h.bearer(h.login("analyst1")))
    assert resp.status_code == 422
    assert _err(resp)["code"] == "E-API-002"


def test_t_api_34_case_detail_and_unknown_case(h: Harness) -> None:
    headers = h.bearer(h.login("analyst1"))
    detail = h.client.get(f"{CASES}/CASE-A001", headers=headers).json()
    assert detail["status"] == "AWAITING_APPROVAL"
    assert [s["status"] for s in detail["status_history"]] == [
        "DRAFT",
        "QUEUED",
        "RUNNING",
        "AWAITING_APPROVAL",
    ]
    assert detail["case_version"] == 4
    assert _err(h.client.get(f"{CASES}/CASE-ZZZ", headers=headers))["code"] == "E-API-005"
    assert h.client.get(f"{CASES}/bad%20id!", headers=headers).status_code == 422


def test_t_api_35_review_packet_carries_binding_values_and_blocking(h: Harness) -> None:
    headers = h.bearer(h.login("officer1"))
    a = h.client.get(f"{CASES}/CASE-A001/review", headers=headers).json()
    b = h.client.get(f"{CASES}/CASE-B001/review", headers=headers).json()
    for packet in (a, b):
        assert {"case_version", "run_no", "proposal_hash", "cam_hash"} <= packet.keys()
        assert packet["proposal_hash"] == packet["proposal"]["proposal_hash"]
        assert packet["cam_hash"] == packet["cam"]["cam_hash"]
        assert packet["synthetic"] is True
    assert a["blocking"]["blocked"] is False
    assert b["blocking"] == {
        "blocked": True,
        "open_objections": 1,
        "open_hard": 1,
        "open_critical": 1,
        "reasons": ["CIRCULAR_TRADING"],
    }
    assert all(ev.startswith("ev:") for f in b["findings"] for ev in f["ev_ids"])


def test_t_api_36_document_text_is_returned_as_plain_data(h: Harness) -> None:
    c = h.client.get(f"{CASES}/CASE-C001/review", headers=h.bearer(h.login("officer1"))).json()
    texts = [o["text"] for o in c["objections"]]
    assert any(
        "<script>alert(1)</script>" in t for t in texts
    )  # verbatim string; the UI renders it as text


def test_t_api_37_untrusted_fields_are_marked_in_openapi(h: Harness) -> None:
    schemas = h.client.get("/openapi.json").json()["components"]["schemas"]
    assert schemas["CamSentenceView"]["properties"]["text"]["x-untrusted"] is True
    assert schemas["CaseSummary"]["properties"]["applicant_label"]["x-untrusted"] is True


def test_t_api_38_create_case_requires_idempotency_key(h: Harness) -> None:
    headers = h.bearer(h.login("officer1"))
    body = {"applicant_label": "SYNTHETIC D"}
    assert _err(h.client.post(CASES, json=body, headers=headers))["code"] == "E-API-007"
    bad = {**headers, "Idempotency-Key": "short"}
    assert _err(h.client.post(CASES, json=body, headers=bad))["code"] == "E-API-002"


def test_t_api_39_create_case_is_idempotent(h: Harness) -> None:
    headers = h.as_user("officer1")
    body = {"applicant_label": "SYNTHETIC D"}
    first = h.client.post(CASES, json=body, headers=headers)
    again = h.client.post(CASES, json=body, headers=headers)
    assert first.status_code == again.status_code == 201
    assert first.json()["case_id"] == again.json()["case_id"]
    assert first.json()["status"] == "DRAFT"
    changed = h.client.post(CASES, json={"applicant_label": "SYNTHETIC E"}, headers=headers)
    assert changed.status_code == 409
    assert _err(changed)["code"] == "E-API-003"
    events, _ = h.services.list_audit(None, AuditAction.CASE_CREATED, 0, 10)
    assert len(events) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"applicant_label": ""},
        {"applicant_label": "X" * 121},
        {
            "applicant_label": "X",
            "requested_amount_paise": 1,
        },  # not part of creation (extra=forbid)
        {},
    ],
)
def test_t_api_40_create_case_validation(h: Harness, body: dict[str, object]) -> None:
    resp = h.client.post(CASES, json=body, headers=h.as_user("officer1"))
    assert resp.status_code == 422
    assert _err(resp)["code"] == "E-API-002"


def test_t_api_41_start_run_on_new_case_then_not_again(h: Harness) -> None:
    headers = h.as_user("officer1")
    case_id = h.client.post(CASES, json={"applicant_label": "SYNTHETIC D"}, headers=headers).json()[
        "case_id"
    ]
    run_headers = {**headers, "Idempotency-Key": str(uuid.uuid4())}
    run = h.client.post(f"{CASES}/{case_id}/runs", headers=run_headers)
    assert run.status_code == 202
    assert run.json()["run_no"] == 1
    assert run.json()["status"] == "QUEUED"
    replay = h.client.post(f"{CASES}/{case_id}/runs", headers=run_headers)
    assert replay.json() == run.json()
    again = h.client.post(
        f"{CASES}/{case_id}/runs", headers={**headers, "Idempotency-Key": str(uuid.uuid4())}
    )
    assert again.status_code == 409
    assert _err(again)["code"] == "E-API-008"


def test_t_api_42_review_packet_for_case_without_one(h: Harness) -> None:
    headers = h.as_user("officer1")
    case_id = h.client.post(CASES, json={"applicant_label": "SYNTHETIC D"}, headers=headers).json()[
        "case_id"
    ]
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=headers)
    assert resp.status_code == 409
    assert _err(resp)["code"] == "E-API-008"


def test_t_api_126_the_dev_services_name_the_missing_run(h: Harness) -> None:
    """R-RS-04 on the dev stand-in: a new case has no run, so the review request names RUN."""
    headers = h.as_user("officer1")
    case_id = h.client.post(CASES, json={"applicant_label": "SYNTHETIC E"}, headers=headers).json()[
        "case_id"
    ]
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=headers)
    assert resp.status_code == 409
    assert _err(resp)["details"] == {
        "status": "DRAFT",
        "reason": "NO_REVIEW_PACKET",
        "missing": "RUN",
    }


def test_t_api_136_demo_memos_show_values_not_raw_placeholders(h: Harness) -> None:
    """The memo text of every demo case is what the officer reads: no `{NAME}` placeholder is left in it, and the
    average bank balance is the same number as the case's own ABB metric."""
    headers = h.as_user("officer1")
    for case_id in ("CASE-A001", "CASE-B001", "CASE-C001"):
        packet = h.client.get(f"{CASES}/{case_id}/review", headers=headers).json()
        texts = [s["text"] for s in packet["cam"]["sentences"]] + packet["cam"]["limitations"]
        assert texts
        for text in texts:
            assert "{" not in text and "}" not in text, (case_id, text)

    packet = h.client.get(f"{CASES}/CASE-A001/review", headers=headers).json()
    abb = next(m["value_text"] for m in packet["metrics"] if m["code"] == "ABB")
    assert packet["cam"]["sentences"][0]["text"] == (
        f"Average bank balance over 12 months is {format_inr(int(abb))} (synthetic)."
    )
