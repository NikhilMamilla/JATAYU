"""A validated `ScanReport` -> contract `ScanSignal`s with kind-S evidence ids. Parent side: no PDF library.

Evidence ids are `ev:{doc_short}:S:p###:r###`: the page the signal is on (page 0 for a whole-document signal) and
a 1-based ordinal among that page's signals, in the order the scan found them (a page's order is the page's
drawing order, so it is the same on every run). Built with `contracts.ids.make_ev_id` directly because the
`evidence_builder` helper is not in `integration` yet; the rules are the same (S rows are 1-based, page 0 only
for whole-document evidence).

Never raises for a report that passed validation: a page that somehow carries more signals than an evidence
row can number keeps the first 999 and the loss is returned, so the caller can mark the scan incomplete.
"""

from __future__ import annotations

from typing import NamedTuple

from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.ports import ScanSignal
from saakshya.ingestion.scan.report import ScanReport

MAX_ROW = 999


class SignalConversion(NamedTuple):
    signals: tuple[ScanSignal, ...]
    dropped: int
    """Signals that did not fit in an evidence row number. Non-zero means the scan is incomplete."""


def to_scan_signals(report: ScanReport, doc_id: str, doc_sha256: str) -> SignalConversion:
    """Build the contract signals of `report` for the document `doc_id` whose content hash is `doc_sha256`."""
    next_row: dict[int, int] = {}
    signals: list[ScanSignal] = []
    dropped = 0
    for draft in sorted(
        report.signals, key=lambda d: d.page
    ):  # stable: keeps the scan's own order per page
        row = next_row.get(draft.page, 0) + 1
        if row > MAX_ROW:
            dropped += 1
            continue
        next_row[draft.page] = row
        signals.append(
            ScanSignal(
                ev_id=make_ev_id(doc_sha256, "S", draft.page, row),
                doc_id=doc_id,
                signal_kind=draft.kind,
                page=draft.page,
                bbox_cpt=draft.bbox_cpt,
                severity=draft.severity,
                detector_id=draft.detector_id,
                detail=draft.detail,
            )
        )
    return SignalConversion(tuple(signals), dropped)
