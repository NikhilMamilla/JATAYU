"""T-SLT-01..: the officer-stated slot of a bank statement, the INTERIM account hash and the account conflict rule
(W3, R-HK-13, decided Tue 15 Dec 2026: Option A with four conditions).

The officer states the holder's role, the account type, the holder and the bank (IFSC) at upload; the PDF does not
say them. The INTERIM `account_no_hash` is never a secret and never an identity, and accounts that differ in case, bank, holder or last four
digits get different hashes (accounts that share all five are one account to it)."""

from __future__ import annotations

import hashlib
import re
from datetime import date
from pathlib import Path

import pytest
from synthetic.renderers.bank_statement import masked_account, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from tests.ingestion.fakes import (
    FakeOriginals,
    FakeReader,
    FakeStore,
    FakeWriter,
    in_process_runner,
)

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion import slots
from saakshya.ingestion.service import IngestionService, StatementContext
from saakshya.ingestion.slots import (
    BankSlot,
    SlotStatementContexts,
    interim_account_hash,
)

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-SLT-0001"
IFSC = "SYNB0000001"
B = build_scenario_b(1)[0].bank_statements


def slot(
    role: str = "APPLICANT", holder: str = "ACME TRADERS", ifsc: str = IFSC, kind: str = "CURRENT"
) -> BankSlot:
    return BankSlot.parse(role=role, account_type=kind, holder=holder, bank_ifsc=ifsc)


# -- the slot ---------------------------------------------------------------------------------------------------
def test_slt_01_a_valid_slot_is_accepted_and_the_holder_key_is_normalised() -> None:
    s = slot(holder="  acme   traders ")
    assert (s.role, s.account_type, s.bank_ifsc) == ("APPLICANT", "CURRENT", IFSC)
    assert s.holder_key == "ACME TRADERS"


@pytest.mark.parametrize("role", ["", "GUARANTOR", "applicant", "ADMIN"])
def test_slt_02_a_role_outside_the_contract_is_refused(role: str) -> None:
    with pytest.raises(ValueError):
        slot(role=role)


@pytest.mark.parametrize("kind", ["", "CURRENT ", "current", "WALLET"])
def test_slt_03_an_account_type_outside_the_contract_is_refused(kind: str) -> None:
    with pytest.raises(ValueError):
        slot(kind=kind)


@pytest.mark.parametrize(
    "ifsc",
    [
        "",
        "SYNB0001",
        "synb0000001",
        "SYNB1000001",
        "SYNB0000001X",
        "SYN" + chr(0x00C7) + "0000001",
        "SYNB0000001\n",
    ],
)
def test_slt_04_an_ifsc_must_be_four_letters_a_zero_and_six_characters_in_ascii(ifsc: str) -> None:
    with pytest.raises(ValueError):
        slot(ifsc=ifsc)


CYRILLIC_A = chr(0x0430)
ZERO_WIDTH_SPACE = chr(0x200B)


@pytest.mark.parametrize(
    "holder",
    [
        "",
        "   ",
        "A" * 101,
        "ACME" + CYRILLIC_A,
        "ACME" + ZERO_WIDTH_SPACE + "TRADERS",
        "ACME\x00",
        "ACME\tTRADERS\n",
    ],
)
def test_slt_05_a_holder_label_must_be_printable_ascii_and_short(holder: str) -> None:
    with pytest.raises(ValueError):
        slot(holder=holder)


# -- the INTERIM hash -------------------------------------------------------------------------------------------
def test_slt_06_the_interim_hash_is_a_lowercase_sha256_and_is_named_interim() -> None:
    value = interim_account_hash(CASE, IFSC, "ACME TRADERS", "XXXXXXXX1234")
    assert re.fullmatch(r"[0-9a-f]{64}", value)
    assert slots.INTERIM_ACCOUNT_HASH is True
    doc = (interim_account_hash.__doc__ or "") + (slots.__doc__ or "")
    assert "INTERIM" in doc and "never a secret" in doc and "never an identity" in doc


def test_slt_07_the_same_last_four_digits_do_not_merge_accounts_that_differ_in_bank_or_holder() -> (
    None
):
    """Condition 4: bank and holder are in the hash input, so accounts that print the same last four digits
    get different hashes unless bank, holder and case are all the same (then it is one account to the hash)."""
    base = interim_account_hash(CASE, IFSC, "ACME TRADERS", "XXXXXXXX1234")
    assert (
        interim_account_hash(CASE, "SYNB0000002", "ACME TRADERS", "XXXXXXXX1234") != base
    )  # other bank
    assert interim_account_hash(CASE, IFSC, "BETA TRADERS", "XXXXXXXX1234") != base  # other holder
    assert interim_account_hash("SYN-CASE-SLT-0002", IFSC, "ACME TRADERS", "XXXXXXXX1234") != base
    assert interim_account_hash(CASE, IFSC, "ACME TRADERS", "XXXXXXXX1235") != base
    assert (
        interim_account_hash(CASE, IFSC, "ACME TRADERS", "XXXXXXXX1234") == base
    )  # and it is stable


def test_slt_08_the_hash_input_cannot_be_split_two_ways() -> None:
    """A field boundary is part of the input: moving text across it changes the hash."""
    a = interim_account_hash("c", "SYNB0000001", "A B", "XXXXXXXX1234")
    b = interim_account_hash("c", "SYNB0000001A", " B", "XXXXXXXX1234")
    assert a != b


def test_slt_09_the_hash_never_carries_an_account_number_or_a_holder_name_in_clear() -> None:
    value = interim_account_hash(CASE, IFSC, "ACME TRADERS", "XXXXXXXX1234")
    assert "1234" not in value and "ACME" not in value


# -- the provider -----------------------------------------------------------------------------------------------
def test_slt_10_the_provider_builds_the_context_from_the_slot_and_the_printed_account() -> None:
    s = slot(role="RELATED_ENTITY", holder="BETA TRADERS", kind="OD")
    doc = Document(
        doc_id="DOC-SLT-1",
        case_id=CASE,
        sha256="a" * 64,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=9,
    )
    contexts = SlotStatementContexts(lambda doc_id: s if doc_id == "DOC-SLT-1" else None)
    got = contexts.context_for(doc, "XXXXXXXX1234")
    assert got == StatementContext(
        account_holder_key="BETA TRADERS",
        account_no_hash=interim_account_hash(CASE, IFSC, "BETA TRADERS", "XXXXXXXX1234"),
        holder_role="RELATED_ENTITY",
        account_type="OD",
    )


def test_slt_11_no_slot_or_no_printed_account_is_none_never_a_guess() -> None:
    doc = Document(
        doc_id="DOC-SLT-2",
        case_id=CASE,
        sha256="b" * 64,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=9,
    )
    assert SlotStatementContexts(lambda _d: None).context_for(doc, "XXXXXXXX1234") is None
    assert SlotStatementContexts(lambda _d: slot()).context_for(doc, None) is None
    assert SlotStatementContexts(lambda _d: slot()).context_for(doc, "") is None


# -- the service: the same last four digits, and the collision rule -------------------------------------------
def with_masked_of(statement: BankStatement, reference: BankStatement) -> BankStatement:
    """`statement` re-keyed so it prints the same masked account (the same last four digits) as `reference`."""
    wanted = int(reference.account_no_hash[:8], 16) % 10000
    current = int(statement.account_no_hash[:8], 16)
    shifted = current - (current % 10000) + wanted
    return statement.model_copy(
        update={"account_no_hash": f"{shifted:08x}" + statement.account_no_hash[8:]}
    )


def doc_of(doc_id: str, data: bytes) -> Document:
    return Document(
        doc_id=doc_id,
        case_id=CASE,
        sha256=hashlib.sha256(data).hexdigest(),
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=len(data),
    )


def run_service(pdfs: dict[str, bytes], contexts: object) -> tuple[object, FakeStore]:
    docs = [doc_of(doc_id, data) for doc_id, data in pdfs.items()]
    store = FakeStore()
    service = IngestionService(
        readers=lambda _case: FakeReader(docs),  # type: ignore[arg-type,return-value]
        originals=FakeOriginals({d.sha256: pdfs[d.doc_id] for d in docs}),
        writers=lambda case, run: FakeWriter(store, case, run),
        contexts=contexts,  # type: ignore[arg-type]
        runner=in_process_runner,  # type: ignore[arg-type]
    )
    return service.ingest_case(CASE, 1), store


def test_slt_12_two_accounts_with_the_same_last_four_digits_are_both_ingested_and_not_merged() -> (
    None
):
    first, second = B[0], with_masked_of(B[1], B[0])
    assert masked_account(first) == masked_account(
        second
    )  # the premise: the same printed last four digits
    pdfs = {
        "DOC-SLT-A": render_bank_statement(first).pdf,
        "DOC-SLT-B": render_bank_statement(second).pdf,
    }
    slots_by_doc = {
        "DOC-SLT-A": slot(role="APPLICANT", holder="ACME TRADERS"),
        "DOC-SLT-B": slot(role="RELATED_ENTITY", holder="BETA TRADERS"),
    }
    report, store = run_service(pdfs, SlotStatementContexts(slots_by_doc.get))
    assert [p.parse_status in ("PARSED", "PARTIAL") for p in report.documents] == [True, True]  # type: ignore[attr-defined]
    hashes = {s.account_no_hash for s in store.statements.values()}
    assert len(store.statements) == 2 and len(hashes) == 2  # two statements, two different hashes


class Forced:
    """Contexts with a chosen hash, to force a collision whatever the slot rules would give."""

    def __init__(self, by_doc: dict[str, StatementContext]) -> None:
        self.by_doc = by_doc

    def context_for(
        self, document: Document, account_masked: str | None = None
    ) -> StatementContext | None:
        return self.by_doc.get(document.doc_id)


def ctx(holder: str, kind: str = "CURRENT", hash_: str = "c" * 64) -> StatementContext:
    return StatementContext(
        account_holder_key=holder,
        account_no_hash=hash_,
        holder_role="APPLICANT",
        account_type=kind,  # type: ignore[arg-type]
    )


def two_pdfs() -> dict[str, bytes]:
    return {
        "DOC-SLT-A": render_bank_statement(B[0]).pdf,
        "DOC-SLT-B": render_bank_statement(B[1]).pdf,
    }


@pytest.mark.parametrize(
    ("other_holder", "other_kind"), [("BETA TRADERS", "CURRENT"), ("ACME TRADERS", "OD")]
)
def test_slt_13_the_same_hash_with_another_holder_or_type_refuses_the_second_document(
    other_holder: str, other_kind: str
) -> None:
    """A forced collision: the same account hash, a different holder key (or a different account type). The second
    document, in document id order, is refused with E-ING-012 and nothing is written for it; the first stays."""
    contexts = Forced(
        {"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx(other_holder, other_kind)}
    )
    report, store = run_service(two_pdfs(), contexts)
    first, second = report.documents  # type: ignore[attr-defined]
    assert first.parse_status in ("PARSED", "PARTIAL")
    assert (second.doc_id, second.parse_status, second.error_code) == (
        "DOC-SLT-B",
        "FAILED",
        "E-ING-012",
    )
    assert len(store.statements) == 1  # nothing for the second
    (written,) = store.statements.values()
    assert written.account_holder_key == "ACME TRADERS"  # the first is untouched
    assert all(e.doc_id == "DOC-SLT-A" for e in store.evidence.values())
    assert store.done == {
        "DOC-SLT-A": first.parse_status,
        "DOC-SLT-B": "FAILED",
    }  # a failure is still checkpointed
    issue = [i for i in report.quality if i.doc_id == "DOC-SLT-B"]  # type: ignore[attr-defined]
    assert [(i.code, i.params["error_code"]) for i in issue] == [("EXTRACTION_FAILED", "E-ING-012")]
    assert (
        "ACME" not in repr(issue) and "BETA" not in repr(issue) and "ccccc" not in repr(issue)
    )  # no identity in it


def pdfs_with_periods(first: tuple[date, date], second: tuple[date, date]) -> dict[str, bytes]:
    """Two statements of scenario B rendered with the given periods (the period is printed, so it is parsed)."""
    one = B[0].model_copy(update={"period_start": first[0], "period_end": first[1]})
    two = B[1].model_copy(update={"period_start": second[0], "period_end": second[1]})
    return {
        "DOC-SLT-A": render_bank_statement(one).pdf,
        "DOC-SLT-B": render_bank_statement(two).pdf,
    }


Q1 = (date(2025, 4, 1), date(2025, 6, 30))
Q2 = (date(2025, 7, 1), date(2025, 9, 30))
OVERLAPS_Q1 = (date(2025, 6, 15), date(2025, 9, 30))


def test_slt_14_the_same_hash_with_the_same_holder_and_type_and_another_period_is_one_account_and_both_stay() -> (
    None
):
    """Two statements of one account for two different periods share a hash: that is not a conflict. (Decision 61,
    PR-B: this test used to render two statements with the same period; the same period is now an overlap.)"""
    contexts = Forced({"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx("ACME TRADERS")})
    report, store = run_service(pdfs_with_periods(Q1, Q2), contexts)
    assert all(p.parse_status in ("PARSED", "PARTIAL") for p in report.documents)  # type: ignore[attr-defined]
    assert len(store.statements) == 2


def test_slt_19_a_second_statement_whose_period_overlaps_one_in_the_same_slot_is_refused() -> None:
    """Decision 61: the interim hash cannot tell two accounts that share case, bank, holder, type and last four digits
    apart, so a second statement for the same period of that slot is refused (E-ING-012), never merged."""
    contexts = Forced({"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx("ACME TRADERS")})
    report, store = run_service(pdfs_with_periods(Q1, OVERLAPS_Q1), contexts)
    first, second = report.documents  # type: ignore[attr-defined]
    assert first.parse_status in ("PARSED", "PARTIAL")
    assert (second.doc_id, second.parse_status, second.error_code) == (
        "DOC-SLT-B",
        "FAILED",
        "E-ING-012",
    )
    assert len(store.statements) == 1  # nothing for the second
    assert all(e.doc_id == "DOC-SLT-A" for e in store.evidence.values())
    assert store.done == {"DOC-SLT-A": first.parse_status, "DOC-SLT-B": "FAILED"}
    issue = [i for i in report.quality if i.doc_id == "DOC-SLT-B"]  # type: ignore[attr-defined]
    assert [(i.code, i.params["error_code"]) for i in issue] == [("EXTRACTION_FAILED", "E-ING-012")]
    assert "ACME" not in repr(issue) and "2025" not in repr(
        issue
    )  # no holder and no date in the issue


def test_slt_20_two_adjacent_periods_do_not_overlap_and_both_are_ingested() -> None:
    contexts = Forced({"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx("ACME TRADERS")})
    adjacent = (date(2025, 7, 1), date(2025, 9, 30))  # the day after the first period ends
    report, store = run_service(pdfs_with_periods(Q1, adjacent), contexts)
    assert all(p.parse_status in ("PARSED", "PARTIAL") for p in report.documents)  # type: ignore[attr-defined]
    assert len(store.statements) == 2


def test_slt_21_one_shared_day_is_an_overlap() -> None:
    contexts = Forced({"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx("ACME TRADERS")})
    touching = (date(2025, 6, 30), date(2025, 9, 30))  # starts on the day the first period ends
    report, _ = run_service(pdfs_with_periods(Q1, touching), contexts)
    assert [p.error_code for p in report.documents] == [None, "E-ING-012"]  # type: ignore[attr-defined]


def test_slt_22_a_different_holder_key_never_collides_even_for_the_same_period() -> None:
    """Through the real slot provider: the holder key is in the hash input, so the same period under another
    holder is another account and both are ingested."""
    slots_by_doc = {
        "DOC-SLT-A": slot(role="APPLICANT", holder="ACME TRADERS"),
        "DOC-SLT-B": slot(role="RELATED_ENTITY", holder="BETA TRADERS"),
    }
    first, second = B[0], with_masked_of(B[1], B[0])  # the same printed last four digits too
    pdfs = {
        "DOC-SLT-A": render_bank_statement(first).pdf,
        "DOC-SLT-B": render_bank_statement(second).pdf,
    }
    report, store = run_service(pdfs, SlotStatementContexts(slots_by_doc.get))
    assert all(p.parse_status in ("PARSED", "PARTIAL") for p in report.documents)  # type: ignore[attr-defined]
    assert len({s.account_no_hash for s in store.statements.values()}) == 2


def test_slt_23_the_same_period_for_another_bank_is_another_slot_and_both_are_ingested() -> None:
    slots_by_doc = {
        "DOC-SLT-A": slot(ifsc="SYNB0000001"),
        "DOC-SLT-B": slot(ifsc="SYNB0000002"),
    }
    first, second = B[0], with_masked_of(B[1], B[0])
    pdfs = {
        "DOC-SLT-A": render_bank_statement(first).pdf,
        "DOC-SLT-B": render_bank_statement(second).pdf,
    }
    report, store = run_service(pdfs, SlotStatementContexts(slots_by_doc.get))
    assert all(p.parse_status in ("PARSED", "PARTIAL") for p in report.documents)  # type: ignore[attr-defined]
    assert len(store.statements) == 2


def test_slt_15_the_refusal_is_deterministic_and_a_replay_changes_nothing() -> None:
    contexts = Forced({"DOC-SLT-A": ctx("ACME TRADERS"), "DOC-SLT-B": ctx("BETA TRADERS")})
    docs = two_pdfs()
    report, store = run_service(docs, contexts)
    changes = store.changes
    again, _ = run_service(docs, contexts)
    assert again == report  # the same one is refused every time (the later document id)
    docs_service = IngestionService(
        readers=lambda _c: FakeReader([doc_of(i, d) for i, d in docs.items()]),  # type: ignore[arg-type,return-value]
        originals=FakeOriginals({hashlib.sha256(d).hexdigest(): d for d in docs.values()}),
        writers=lambda case, run: FakeWriter(store, case, run),
        contexts=contexts,  # type: ignore[arg-type]
        runner=in_process_runner,  # type: ignore[arg-type]
    )
    docs_service.ingest_case(CASE, 1)  # replay into the same store
    assert store.changes == changes


def test_slt_16_the_slot_source_keeps_the_interim_hash_out_of_secrets_and_logs() -> None:
    source = Path("src/saakshya/ingestion/slots.py").read_text(encoding="utf-8")
    assert "import logging" not in source and "print(" not in source
    assert "\\d" not in source  # ASCII digits only


# -- the INTERIM hash must go when the HMAC scheme lands (R-HK-13 condition 3) ---------------------------------
def _files_using_hmac(root: Path) -> list[str]:
    """Source files under `root` that build an HMAC (`hmac.new`, `hmac.digest`, `hmac.HMAC`): the scheme of decision
    38. `hmac.compare_digest` (a constant-time compare, used by `validate/hashing.py`) is not a scheme."""
    pattern = re.compile(r"\bhmac\.(new|digest|HMAC)\(|from hmac import[^\n]*\b(new|digest|HMAC)\b")
    return sorted(
        str(f) for f in root.rglob("*.py") if pattern.search(f.read_text(encoding="utf-8"))
    )


def test_slt_17_the_build_fails_if_an_hmac_scheme_lands_while_the_interim_hash_is_still_in_use() -> (
    None
):
    """Condition 3: when ingestion starts using `hmac`, `INTERIM_ACCOUNT_HASH` and `interim_account_hash` must be
    removed in the same change. Until then this finds no HMAC use; the day it does, this test fails."""
    ingestion = Path(slots.__file__).parent
    assert slots.INTERIM_ACCOUNT_HASH is True
    assert _files_using_hmac(ingestion) == [], (
        "an HMAC scheme now exists: remove interim_account_hash and INTERIM_ACCOUNT_HASH (R-HK-13, condition 3)"
    )


def test_slt_18_the_hmac_finder_sees_a_scheme_and_ignores_a_compare(tmp_path: Path) -> None:
    """The check above is not vacuous: it reports files that build an HMAC and ignores `compare_digest`."""
    (tmp_path / "a.py").write_text("import hmac\nhmac.new(key, msg, 'sha256')\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("from hmac import digest\n", encoding="utf-8")
    (tmp_path / "c.py").write_text("import hmac\nhmac.compare_digest(a, b)\n", encoding="utf-8")
    assert [Path(f).name for f in _files_using_hmac(tmp_path)] == ["a.py", "b.py"]
