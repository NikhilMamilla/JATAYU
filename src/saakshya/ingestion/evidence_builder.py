"""ingestion.evidence_builder: deterministic evidence ids for every extracted fact.

Will build every id with `contracts.ids.make_ev_id(doc_sha256, kind, page, row)` and never format an id
by hand. Rules (CCR-001 decisions items 6 and 12a, design note section 4):
- pages are 1-based physical order; page 0 holds whole-document evidence only (metadata, revisions,
  embedded files);
- P: one per page, row 0; `BankStatement.doc_ev_id` is the page-1 P id;
- T: page where the row starts (>= 1), row = 1-based ordinal among transaction rows on that page;
- R: page >= 1, row = 1-based ordinal among non-transaction table rows on that page;
- F and S: row = 1-based ordinal of the field or signal on its page; page 0 only for whole-document ones.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Every function raises `NotImplementedError` and returns nothing; no id is
ever produced by a placeholder.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations


def page_ev_id(doc_sha256: str, page: int) -> str:
    """Kind P id for physical page `page` (>= 1), row 0."""
    raise NotImplementedError("PLANNED: page evidence ids (kind P), Week 2")


def transaction_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind T id: the transaction's start page and its 1-based ordinal among transaction rows."""
    raise NotImplementedError("PLANNED: transaction evidence ids (kind T), Week 2")


def table_row_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind R id: a non-transaction table row (opening line, zero-amount line, summary)."""
    raise NotImplementedError("PLANNED: table-row evidence ids (kind R), Week 2")


def field_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind F id: the 1-based ordinal of the field on its page; page 0 for whole-document fields."""
    raise NotImplementedError("PLANNED: field evidence ids (kind F), Week 2")


def scan_signal_ev_id(doc_sha256: str, page: int, ordinal: int) -> str:
    """Kind S id: the 1-based ordinal of the signal on its page; page 0 for whole-document signals."""
    raise NotImplementedError("PLANNED: scan-signal evidence ids (kind S), Week 2")
