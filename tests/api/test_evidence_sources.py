"""T-API-140..: readable sources. An evidence id says what it points at: a bank row gives the stored
transaction's date, party, amount and direction; another paper gives its type and the field that cites the id.
A list of up to 50 ids is read in one request with the same access check as the single read."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import StoreHarness

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement, KycPack
from saakshya.contracts.transactions import Transaction
from saakshya.store import db
from saakshya.store.repos import bank_statements, documents, evidence, parsed_docs

pytestmark = pytest.mark.unit

CASES = "/api/v1/cases"
BANK_SHA = "a" * 64
KYC_SHA = "b" * 64
HOSTILE_PARTY = "<b>Kavya Agencies</b>"


def _code(resp: object) -> str:
    return str(resp.json()["error"]["code"])  # type: ignore[attr-defined]


@pytest.fixture
def store(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _evidence(case_id: str, doc_id: str, ev_id: str, kind: str, page: int, row: int) -> Evidence:
    return Evidence(
        ev_id=ev_id,
        case_id=case_id,
        doc_id=doc_id,
        page=page,
        row=row,
        kind=kind,
        extraction_source=ExtractionSource.PDF_TEXT,
        text_excerpt="SYNTHETIC ROW",
        created_run_no=1,
    )


def _seed(h: StoreHarness, case_id: str) -> dict[str, str]:
    """A synthetic bank statement with two rows and a KYC record with a PAN field, all of run 1."""
    bank_doc, kyc_doc = f"{case_id}-BANK", f"{case_id}-KYC"
    out_ev = make_ev_id(BANK_SHA, "T", 1, 3)
    in_ev = make_ev_id(BANK_SHA, "T", 1, 4)
    pan_ev = make_ev_id(KYC_SHA, "F", 1, 2)
    account = "c" * 64
    at = h.clock.now()
    with db.transaction(h.conn):
        for doc_id, sha, doc_type in (
            (bank_doc, BANK_SHA, DocType.BANK_STATEMENT),
            (kyc_doc, KYC_SHA, DocType.KYC),
        ):
            documents.insert_document(
                h.conn,
                Document(
                    doc_id=doc_id,
                    case_id=case_id,
                    sha256=sha,
                    doc_type=doc_type,
                    page_count=1,
                    size_bytes=1024,
                ),
                at=at,
            )
        for ev_id, doc_id, kind, row in (
            (out_ev, bank_doc, "T", 3),
            (in_ev, bank_doc, "T", 4),
            (pan_ev, kyc_doc, "F", 2),
        ):
            evidence.insert_evidence(h.conn, _evidence(case_id, doc_id, ev_id, kind, 1, row))
        txn = {
            "statement_id": "STMT-AAAAAA-01",
            "account_holder_key": "SYN-HOLDER",
            "account_no_hash": account,
        }
        bank_statements.insert_bank_statement(
            h.conn,
            case_id,
            1,
            BankStatement(
                statement_id="STMT-AAAAAA-01",
                doc_ev_id=make_ev_id(BANK_SHA, "P", 1, 0),
                account_holder_key="SYN-HOLDER",
                account_no_hash=account,
                holder_role="APPLICANT",
                account_type="CURRENT",
                period_start="2025-04-01",
                period_end="2025-04-30",
                transactions=(
                    Transaction(
                        ev_id=out_ev,
                        seq=3,
                        txn_date="2025-04-10",
                        direction="DR",
                        amount_paise=2_50_000_00,
                        narration="SYNTHETIC NEFT",
                        counterparty_raw=HOSTILE_PARTY,
                        **txn,
                    ),
                    Transaction(
                        ev_id=in_ev,
                        seq=4,
                        txn_date="2025-04-12",
                        direction="CR",
                        amount_paise=1_00_000_00,
                        narration="SYNTHETIC CASH",
                        **txn,
                    ),
                ),
            ),
            at=at,
        )
        parsed_docs.insert_kyc_pack(
            h.conn,
            case_id,
            1,
            KycPack(subject="APPLICANT", pan="ABCDE1234F", field_ev_ids={"pan": pan_ev}),
            at=at,
        )
    return {"out": out_ev, "in": in_ev, "pan": pan_ev}


def test_t_api_140_a_bank_row_reads_as_date_party_amount_and_direction(
    store: StoreHarness,
) -> None:
    case_id = store.create_case()
    ids = _seed(store, case_id)
    resp = store.client.get(
        f"{CASES}/{case_id}/evidence/{ids['out']}", headers=store.headers("officer1")
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["txn_date"], body["amount_paise"], body["direction"]) == (
        "2025-04-10",
        2_50_000_00,
        "DR",
    )
    assert isinstance(body["amount_paise"], int)  # paise as an integer, never a float
    assert body["party"] == HOSTILE_PARTY  # document text returned as data, as typed
    assert (body["doc_type"], body["field_name"]) == ("BANK_STATEMENT", None)


def test_t_api_141_a_bank_row_without_a_read_party_says_null_not_a_guess(
    store: StoreHarness,
) -> None:
    case_id = store.create_case()
    ids = _seed(store, case_id)
    body = store.client.get(
        f"{CASES}/{case_id}/evidence/{ids['in']}", headers=store.headers("analyst1")
    ).json()
    assert (body["txn_date"], body["direction"], body["party"]) == ("2025-04-12", "CR", None)


def test_t_api_142_another_paper_names_its_type_and_the_field(store: StoreHarness) -> None:
    case_id = store.create_case()
    ids = _seed(store, case_id)
    body = store.client.get(
        f"{CASES}/{case_id}/evidence/{ids['pan']}", headers=store.headers("officer1")
    ).json()
    assert (body["doc_type"], body["field_name"]) == ("KYC", "pan")
    assert body["txn_date"] is None and body["amount_paise"] is None and body["party"] is None


def test_t_api_143_a_list_is_read_in_one_request_in_the_order_asked(store: StoreHarness) -> None:
    case_id = store.create_case()
    ids = _seed(store, case_id)
    asked = [ids["pan"], ids["out"], ids["in"], ids["out"]]  # a repeat is read once
    resp = store.client.get(
        f"{CASES}/{case_id}/evidence",
        params=[("ids", ev) for ev in asked],
        headers=store.headers("officer1"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [item["ev_id"] for item in body["items"]] == [ids["pan"], ids["out"], ids["in"]]
    assert body["missing"] == [] and body["case_id"] == case_id
    assert body["items"][1]["party"] == HOSTILE_PARTY


def test_t_api_144_another_case_s_ids_are_only_listed_as_missing(store: StoreHarness) -> None:
    first, second = store.create_case(), store.create_case()
    ids = _seed(store, first)
    unknown = make_ev_id("d" * 64, "F", 1, 1)
    resp = store.client.get(
        f"{CASES}/{second}/evidence",
        params=[("ids", ids["out"]), ("ids", unknown)],
        headers=store.headers("officer1"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == [] and body["missing"] == [ids["out"], unknown]
    assert HOSTILE_PARTY not in resp.text and "2025-04-10" not in resp.text


def test_t_api_145_the_list_read_writes_nothing(store: StoreHarness) -> None:
    case_id = store.create_case()
    ids = _seed(store, case_id)
    headers = store.headers("analyst1")
    before = store.conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    resp = store.client.get(
        f"{CASES}/{case_id}/evidence", params=[("ids", v) for v in ids.values()], headers=headers
    )
    assert resp.status_code == 200
    after = store.conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    assert after == before and store.count("evidence", case_id) == 3


@pytest.fixture
def dev() -> Harness:
    return Harness()


A_BANK = "ev:A1B2C3:T:p002:r014"


@pytest.mark.parametrize("username", ["officer1", "analyst1", "admin1"])
def test_t_api_146_every_role_that_reads_a_case_reads_the_list(dev: Harness, username: str) -> None:
    resp = dev.client.get(
        f"{CASES}/CASE-A001/evidence",
        params={"ids": A_BANK},
        headers=dev.bearer(dev.login(username)),
    )
    assert resp.status_code == 200, resp.text
    assert [item["ev_id"] for item in resp.json()["items"]] == [A_BANK]


def test_t_api_147_no_token_is_401(dev: Harness) -> None:
    resp = dev.client.get(f"{CASES}/CASE-A001/evidence", params={"ids": A_BANK})
    assert resp.status_code == 401 and _code(resp) == "E-AUTH-004"


def test_t_api_148_an_unknown_case_is_the_single_read_s_404(dev: Harness) -> None:
    resp = dev.client.get(
        f"{CASES}/CASE-NOPE/evidence",
        params={"ids": A_BANK},
        headers=dev.bearer(dev.login("officer1")),
    )
    assert resp.status_code == 404 and _code(resp) == "E-API-005"
    assert A_BANK not in resp.text


@pytest.mark.parametrize(
    "params",
    [
        [],  # at least one id
        [("ids", f"ev:A1B2C3:T:p002:r{n:03d}") for n in range(51)],  # at most 50
        [("ids", "ev:a1b2c3:T:p002:r014")],  # malformed: a validation error, not a lookup
        [("ids", "ev:A1B2C3:T:p002:r01" + chr(0x0664))],  # look-alike digit
    ],
)
def test_t_api_149_an_empty_too_long_or_malformed_list_is_a_validation_error(
    dev: Harness, params: list[tuple[str, str]]
) -> None:
    resp = dev.client.get(
        f"{CASES}/CASE-A001/evidence", params=params, headers=dev.bearer(dev.login("officer1"))
    )
    assert resp.status_code == 422 and _code(resp) == "E-API-002"


def test_t_api_150_fifty_ids_is_allowed(dev: Harness) -> None:
    params = [("ids", f"ev:A1B2C3:T:p002:r{n:03d}") for n in range(50)]
    resp = dev.client.get(
        f"{CASES}/CASE-A001/evidence", params=params, headers=dev.bearer(dev.login("officer1"))
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["items"]) + len(body["missing"]) == 50
