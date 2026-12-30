"""T-MSK-01..08: an analyst never gets a full PAN or bank account number. Rishith.

Every PAN the case holds is read straight from the database (parsed papers and evidence rows), and one evidence row
with a full account number is added. Then every read route an analyst may use is called for the case, and every
answer is searched: an officer sees the numbers (so the search can find them), an analyst sees none. Page pictures
are refused to the analyst, because a picture cannot be masked. Officers and admins are unchanged.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from pathlib import Path
from typing import Final

import pytest
from synthetic.scenarios import build_scenario_a
from tests.api.test_access_sweep import DOORS
from tests.api.test_case_page import _bank_pdf, _upload
from tests.api.test_lifecycle_services import CASES, StoreHarness
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.api.masking import PAGES_REFUSED, mask_text, mask_value
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.store import db
from saakshya.store.repos import evidence

pytestmark = pytest.mark.unit

PAN: Final = re.compile(r"(?<![A-Za-z])[A-Z]{5}[0-9]{4}[A-Z](?![A-Za-z])")
ACCOUNT: Final = "123456789012"  # a made-up account number, written into one synthetic evidence row


# ---------------------------------------------------------------- the masking itself
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("SYNCS1234X", "XXXXXX234X"),
        ("PAN SYNCS1234X of the firm", "PAN XXXXXX234X of the firm"),
        ("GSTIN 36SYNCS1234X1Z5", "GSTIN 36XXXXXX234X1Z5"),
        ("syncs1234x", "XXXXXX234x"),
        (f"NEFT {ACCOUNT} KAVYA", "NEFT XXXXXXXX9012 KAVYA"),
        (f"A/c No:{ACCOUNT}", "A/c No:XXXXXXXX9012"),
        ("XXXXXXXX9012", "XXXXXXXX9012"),  # already masked
        ("145010110", "145010110"),  # a bare figure is not an account number
        ("1.4433", "1.4433"),
        ("10 April 2025, ₹2,50,000 out", "10 April 2025, ₹2,50,000 out"),
        ("ev:AAAAAA:F:p001:r001", "ev:AAAAAA:F:p001:r001"),
        ("CASE-8C6E054868", "CASE-8C6E054868"),
        ("a" * 64, "a" * 64),
        ("POL-DSCR-001", "POL-DSCR-001"),
    ],
)
def test_t_msk_01_mask_text(text: str, masked: str) -> None:
    assert mask_text(text) == masked


@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("A/c 1234 5678 9012", "A/c XXXXXXXXXX9012"),
        ("A/c 1234-5678-9012-3456, SBI", "A/c XXXXXXXXXXXXXXX3456, SBI"),
        ("A/c 2012 3456 7890", "A/c XXXXXXXXXX7890"),  # the first group looks like a year
        ("A/c 1998 7654 3210 1234", "A/c XXXXXXXXXXXXXXX1234"),
        ("A/c 2026-1234-5678-9012", "A/c XXXXXXXXXXXXXXX9012"),
        ("A/c 2012 2034 5678", "A/c XXXXXXXXXX5678"),
        (
            "01-04-2026 1234 5678 9012",
            "01-04-2026 XXXXXXXXXX9012",
        ),  # a date, then an account number
        ("01-04-2026 1234 5678", "01-04-2026 1234 5678"),  # a date and two short numbers
        ("sales 2023 2024 2025", "sales 2023 2024 2025"),  # years
        ("2022 2023 2024 2025 2026", "2022 2023 2024 2025 2026"),
        ("2023-2024 2025-2026", "2023-2024 2025-2026"),
        ("2023 2024 2025 100 200 300", "2023 2024 2025 100 200 300"),
        ("from 01-04-2026 to 31-03-2027", "from 01-04-2026 to 31-03-2027"),  # dates
        ("paid 12,34,56,789 and 2026-12-29", "paid 12,34,56,789 and 2026-12-29"),
    ],
)
def test_t_msk_11_an_account_number_in_groups_is_masked_too(text: str, masked: str) -> None:
    assert mask_text(text) == masked


def test_t_msk_02_mask_value_keeps_the_shape_and_the_numbers() -> None:
    value = {
        "pan": "SYNCS1234X",
        "amount_paise": 123456789012,
        "rows": [{"t": f"NEFT {ACCOUNT}"}, None, True],
    }
    assert mask_value(value) == {
        "pan": "XXXXXX234X",
        "amount_paise": 123456789012,  # a JSON number is never touched
        "rows": [{"t": "NEFT XXXXXXXX9012"}, None, True],
    }


def test_t_msk_16_a_very_long_row_of_years_or_groups_is_read_quickly() -> None:
    years = "2024 " * 40_000
    began = time.monotonic()
    assert mask_text(years) == years
    assert "1234 5678" not in mask_text("1234 5678 9012 " * 10_000)
    assert time.monotonic() - began < 10  # a pattern that rereads the rest each time needs minutes


def test_t_msk_14_a_policy_limit_is_shown_and_nothing_else_gets_through_its_fields() -> None:
    limits = {"threshold_text": "LTE 500000000", "needed": "LTE 500000000"}
    assert mask_value({"policy_results": [limits]}) == {"policy_results": [limits]}
    for field in ("threshold_text", "needed"):
        for text in (f"A/c {ACCOUNT}", f"LTE 500000000 {ACCOUNT}", "LTE 1234 5678 9012"):
            assert ACCOUNT not in mask_value({field: text})[field]
            assert "1234 5678" not in mask_value({field: text})[field]
    assert mask_value({"note": "LTE 500000000"}) == {
        "note": "LTE XXXXX0000"
    }  # any other field: as before


# ---------------------------------------------------------------- the sweep
@pytest.fixture(scope="module")
def case(tmp_path_factory: pytest.TempPathFactory) -> tuple[StoreHarness, str, set[str], str]:
    h = StoreHarness(tmp_path_factory.mktemp("mask") / "saakshya.db")
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    pans: set[str] = set()
    for (payload,) in h.conn.execute(
        "SELECT payload_json FROM parsed_docs WHERE case_id = ?", (case_id,)
    ):
        pans |= set(PAN.findall(payload))
    for (excerpt,) in h.conn.execute(
        "SELECT text_excerpt FROM evidence WHERE case_id = ?", (case_id,)
    ):
        pans |= set(PAN.findall(excerpt or ""))
    doc_id = h.conn.execute(
        "SELECT doc_id FROM documents WHERE case_id = ? LIMIT 1", (case_id,)
    ).fetchone()[0]
    ev_id = make_ev_id("f" * 64, "F", 1, 9)
    with db.transaction(h.conn):
        evidence.insert_evidence(
            h.conn,
            Evidence(
                ev_id=ev_id, case_id=case_id, doc_id=doc_id, page=1, row=9, kind="F",
                extraction_source=ExtractionSource.PDF_TEXT, text_excerpt=f"A/c No {ACCOUNT} SYNTHETIC",
                created_run_no=1,
            ),
        )  # fmt: skip
    return h, case_id, pans, ev_id


def _answers(h: StoreHarness, case_id: str, extra_ev: str, user: str) -> dict[str, str]:
    """Every read an analyst may make about this case, and the two questions, as raw answer texts."""
    headers = h.headers(user)
    review = h.client.get(f"{CASES}/{case_id}/review", headers=headers).json()
    ev_ids = sorted({e for s in review["cam"]["sentences"] for e in s["ev_ids"]} | {extra_ev})
    urls = [
        "/api/v1/auth/me",
        CASES,
        f"{CASES}/{case_id}",
        f"{CASES}/{case_id}/review",
        f"{CASES}/{case_id}/workflow",
        f"{CASES}/{case_id}/message",
        f"{CASES}/{case_id}/consent",
        f"/api/v1/insight/cases/{case_id}/brief",
        f"/api/v1/insight/cases/{case_id}/changes",
        f"/api/v1/insight/cases/{case_id}/plan",
        f"/api/v1/insight/cases/{case_id}/trade-context",
        f"/api/v1/insight/cases/{case_id}/stress?amount_paise=250000000&months=36&rate_change_bps=200",
        "/api/v1/insight/guide",
        "/api/v1/engine",
        "/api/v1/engine/desk",
        "/api/v1/engine/results",
        "/api/v1/sanctions",
        *(f"{CASES}/{case_id}/evidence/{e}" for e in ev_ids),
        *(
            f"{CASES}/{case_id}/evidence?ids={','.join(ev_ids[i : i + 50])}"
            for i in range(0, len(ev_ids), 50)
        ),
    ]
    out = {url: h.client.get(url, headers=headers).text for url in urls}
    for url, body in (
        (
            f"{CASES}/{case_id}/questions",
            {"question": "What is the PAN and the account number of this firm?"},
        ),
        ("/api/v1/insight/questions", {"question": "Show me the PAN of every case"}),
    ):
        out[f"POST {url}"] = h.client.post(url, json=body, headers=headers).text
    return out


def _found(answers: dict[str, str], secrets: set[str]) -> list[tuple[str, str]]:
    return [(url, s) for url, text in answers.items() for s in secrets if s in text]


def test_t_msk_03_the_case_really_holds_pans(case: tuple[StoreHarness, str, set[str], str]) -> None:
    _, _, pans, _ = case
    assert pans, "the scenario has no PAN: the sweep would prove nothing"


def test_t_msk_04_an_officer_sees_the_numbers_so_the_search_can_find_them(
    case: tuple[StoreHarness, str, set[str], str],
) -> None:
    h, case_id, pans, ev_id = case
    found = _found(_answers(h, case_id, ev_id, "officer1"), pans | {ACCOUNT})
    assert {s for _, s in found} & pans, "no route shows a PAN even to an officer"
    assert any(s == ACCOUNT for _, s in found)


def test_t_msk_05_an_analyst_gets_no_full_pan_or_account_number_anywhere(
    case: tuple[StoreHarness, str, set[str], str],
) -> None:
    h, case_id, pans, ev_id = case
    answers = _answers(h, case_id, ev_id, "analyst1")
    assert _found(answers, pans | {ACCOUNT}) == []
    one = json.loads(answers[f"{CASES}/{case_id}/evidence/{ev_id}"])
    assert one["text_excerpt"] == "A/c No XXXXXXXX9012 SYNTHETIC"  # masked, last 4 kept
    for url, text in answers.items():
        assert not text.startswith('{"error":{"code":"E-SYS'), (
            url
        )  # every answer still a real answer


def test_t_msk_15_the_analyst_reads_the_same_limits_as_the_officer(
    case: tuple[StoreHarness, str, set[str], str],
) -> None:
    h, case_id, _, _ = case

    def limits(user: str) -> list[str]:
        headers = h.headers(user)
        review = h.client.get(f"{CASES}/{case_id}/review", headers=headers).json()
        engine = h.client.get("/api/v1/engine", headers=headers).json()
        return [r["threshold_text"] for r in review["policy_results"] + engine["rules"]]

    officer = limits("officer1")
    assert any(re.search("[0-9]{9}", t) for t in officer), "no long limit: this would prove nothing"
    assert limits("analyst1") == officer


def test_t_msk_06_the_admin_is_unchanged(case: tuple[StoreHarness, str, set[str], str]) -> None:
    h, case_id, _, ev_id = case
    one = h.client.get(f"{CASES}/{case_id}/evidence/{ev_id}", headers=h.headers("admin1")).json()
    assert one["text_excerpt"] == f"A/c No {ACCOUNT} SYNTHETIC"


def test_t_msk_07_page_pictures_are_refused_to_the_analyst_in_plain_words(
    tmp_path: Path,
) -> None:
    h = StoreHarness(tmp_path / "saakshya.db")
    case_id = h.create_case()
    doc_id = _upload(h, case_id, _bank_pdf(), tmp_path)
    url = f"{CASES}/{case_id}/documents/{doc_id}/pages/1"
    refused = h.client.get(url, headers=h.headers("analyst1"))
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "E-AUTH-003"
    assert refused.json()["error"]["details"]["reason"] == PAGES_REFUSED
    assert PAGES_REFUSED == "Your role can read the extracted text, not the page pictures."
    for user in ("officer1", "admin1"):
        assert h.client.get(url, headers=h.headers(user)).status_code == 200, user


def test_t_msk_08_a_masked_answer_keeps_its_headers_and_length(
    case: tuple[StoreHarness, str, set[str], str],
) -> None:
    h, case_id, _, ev_id = case
    resp = h.client.get(f"{CASES}/{case_id}/evidence/{ev_id}", headers=h.headers("analyst1"))
    assert resp.status_code == 200
    assert int(resp.headers["content-length"]) == len(resp.content)
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["cache-control"] == "no-store"
    assert "x-request-id" in resp.headers


SWEPT: Final = {  # the path of every read above, as the app names it
    "/api/v1/auth/me",
    "/api/v1/cases",
    "/api/v1/cases/{case_id}",
    "/api/v1/cases/{case_id}/review",
    "/api/v1/cases/{case_id}/workflow",
    "/api/v1/cases/{case_id}/message",
    "/api/v1/cases/{case_id}/consent",
    "/api/v1/insight/cases/{case_id}/brief",
    "/api/v1/insight/cases/{case_id}/changes",
    "/api/v1/insight/cases/{case_id}/plan",
    "/api/v1/insight/cases/{case_id}/trade-context",
    "/api/v1/insight/cases/{case_id}/stress",
    "/api/v1/insight/guide",
    "/api/v1/engine",
    "/api/v1/engine/desk",
    "/api/v1/engine/results",
    "/api/v1/sanctions",
    "/api/v1/cases/{case_id}/evidence/{ev_id}",
    "/api/v1/cases/{case_id}/evidence",
}


def test_t_msk_09_the_sweep_reads_every_route_an_analyst_may_read() -> None:
    """A new read route for every role must be added to the sweep, or this fails (doors: test_access_sweep.py)."""
    analyst_reads = {
        path
        for (method, path), door in DOORS.items()
        if method == "GET" and door in ("any", "public")
    }
    assert analyst_reads - SWEPT == {
        "/api/v1/health",
        "/api/v1/ready",
    }  # no case data, no user data
    assert analyst_reads >= SWEPT


# ---------------------------------------------------------------- what is never masked: our own ids and hashes
HASHES: Final = [hashlib.sha256(str(i).encode()).hexdigest() for i in range(200)]


def test_t_msk_10_a_hash_or_uuid_is_never_changed() -> None:
    """About a third of real SHA-256 values hold a run of 9+ digits; masking one would break the value."""
    assert [h for h in HASHES if mask_text(h) != h] == []
    for value in (str(uuid.UUID(int=123456789012)), uuid.UUID(int=123456789012).hex):
        assert mask_text(value) == value
    assert mask_text(f"sha256 {HASHES[0]} SYNCS1234X") == f"sha256 {HASHES[0]} XXXXXX234X"


@pytest.mark.parametrize(
    "ours",
    [
        "CASE-1234567890",
        "RUN-CASE-1234567890-0001",
        "DEC-1234567890",
        "MSG-123456789012",
        "USER-1234567890",
        "LEDGER-1234567890",
        "UPL-" + "1" * 24,
        "CLAIM-1234567890123456",
        "OBJ-AGENT-FAILED-CASE-1234567890-1-FRAUD",
        "DOC-12345678",
    ],
)
def test_t_msk_11_our_own_ids_stay_whole_in_any_text(ours: str) -> None:
    assert mask_text(ours) == ours
    assert mask_text(f"NEFT {ACCOUNT} for {ours}") == f"NEFT XXXXXXXX9012 for {ours}"


def test_t_msk_12_id_and_hash_fields_are_kept_and_every_other_field_masked() -> None:
    value = {
        "case_id": "CASE-1234567890",
        "proposal_hash": HASHES[1],
        "doc_sha256": HASHES[2],
        "ev_ids": ["ev:AAAAAA:F:p001:r001"],
        "request_id": uuid.UUID(int=123456789012).hex,
        "note": f"PAN SYNCS1234X, A/c {ACCOUNT}",
    }
    assert mask_value(value) == {**value, "note": "PAN XXXXXX234X, A/c XXXXXXXX9012"}


def test_t_msk_13_the_analyst_reads_the_same_ids_and_hashes_as_the_officer(
    case: tuple[StoreHarness, str, set[str], str],
) -> None:
    h, case_id, _, _ = case

    def kept(user: str) -> dict[str, object]:
        review = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers(user)).json()
        listed = h.client.get(CASES, headers=h.headers(user)).json()
        return {
            "hashes": {k: v for k, v in review.items() if k.endswith("_hash")},
            "case_ids": sorted(c["case_id"] for c in listed["items"]),
            "ev_ids": sorted(e for s in review["cam"]["sentences"] for e in s["ev_ids"]),
        }

    officer, analyst = kept("officer1"), kept("analyst1")
    assert officer["hashes"], "the review packet has no hash: the test would prove nothing"
    assert analyst == officer
