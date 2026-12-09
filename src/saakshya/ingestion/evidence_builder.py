"""ingestion.evidence_builder: deterministic evidence ids for every extracted fact.

Builds every id with `contracts.ids.make_ev_id(doc_sha256, kind, page, row)` and never formats an id
by hand. Rules (CCR-001 decisions items 6 and 12a, design note section 4):
- pages are 1-based physical order; page 0 holds whole-document evidence only (metadata, revisions,
  embedded files);
- P: one per page, row 0; `BankStatement.doc_ev_id` is the page-1 P id;
- T: page where the row starts (>= 1), row = 1-based ordinal among transaction rows on that page;
- R: page >= 1, row = 1-based ordinal among non-transaction table rows on that page;
- F and S: row = 1-based ordinal of the field or signal on its page; page 0 only for whole-document ones.

`make_ev_id` only checks ranges, so this module is where the row rules live: a caller cannot ask for a
transaction at row 0 or a table row on page 0. Every function is pure and raises `ValueError` for a
page or ordinal the rules do not allow; none ever returns a made-up id.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE (W2-HK-06 part 1, Mon 7 Dec 2026). The conversion that uses these ids is `bank_evidence`.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from saakshya.contracts.ids import make_ev_id


def _check(page: int, ordinal: int | None, *, first_page: int) -> None:
    if isinstance(page, bool) or not isinstance(page, int) or page < first_page:
        raise ValueError(f"page must be an int >= {first_page}")
    if ordinal is not None and (
        isinstance(ordinal, bool) or not isinstance(ordinal, int) or ordinal < 1
    ):
        raise ValueError("ordinal is 1-based: it must be an int >= 1")


def page_ev_id(doc_sha256: str, page: int) -> str:
    """Kind P id for physical page `page` (>= 1), row 0."""
    _check(page, None, first_page=1)
    return make_ev_id(doc_sha256, "P", page, 0)


def transaction_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind T id: the transaction's start page and its 1-based ordinal among transaction rows."""
    _check(page, ordinal, first_page=1)
    return make_ev_id(doc_sha256, "T", page, ordinal)


def table_row_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind R id: a non-transaction table row (opening line, zero-amount line, summary)."""
    _check(page, ordinal, first_page=1)
    return make_ev_id(doc_sha256, "R", page, ordinal)


def field_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind F id: the 1-based ordinal of the field on its page; page 0 for whole-document fields."""
    _check(page, ordinal, first_page=0)
    return make_ev_id(doc_sha256, "F", page, ordinal)


def scan_signal_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind S id: the 1-based ordinal of the signal on its page; page 0 for whole-document signals."""
    _check(page, ordinal, first_page=0)
    return make_ev_id(doc_sha256, "S", page, ordinal)
