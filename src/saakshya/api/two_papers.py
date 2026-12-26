"""Two papers of one kind that cannot both be true: the engine then uses neither, and the officer must be told.

The rules are the engine's own: one KYC record of the applicant (`agents.credit_risk.facts`) and one GST return for a
month (`kernel.recon.gst_bank`, DUPLICATE_PERIOD). Papers of other months or of an owner are no doubles."""

from __future__ import annotations

import sqlite3
from collections import defaultdict

from saakshya.kernel.recon.gst_bank import months_of
from saakshya.store.repos import parsed_docs


def two_papers(conn: sqlite3.Connection, case_id: str, run_no: int, *, gst_compared: bool) -> str | None:  # fmt: skip
    """One sentence for the case page, or None when every paper is there once.
    `gst_compared`: the bank was compared with the GST returns, so a double return did not block."""
    kyc = sum(k.subject == "APPLICANT" for k in parsed_docs.list_kyc_packs(conn, case_id, run_no))
    returns = {r.model_dump_json(): r for r in parsed_docs.list_gst_returns(conn, case_id, run_no) if r.form == "GSTR3B"}  # fmt: skip
    months: dict[str, int] = defaultdict(int)
    for r in returns.values():
        for month in months_of(r.period) or ():
            months[month.label] += 1
    gst = max(months.values(), default=0)
    found = []
    if kyc > 1:
        found.append(f"{'two' if kyc == 2 else kyc} KYC records")
    if gst > 1 and not gst_compared:
        found.append(f"{'two' if gst == 2 else gst} GST returns for the same months")
    if not found:
        return None
    one = "one is" if len(found) == 1 else "ones are"
    return f"This case has {' and '.join(found)} and the app can't know which {one} right, so please start a new case with only the right {one.split()[0]}."


__all__ = ["two_papers"]
