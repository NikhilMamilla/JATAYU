"""The chaos harness's own checks, tried on a tiny store (no worker, no kill)."""

from __future__ import annotations

import json
import sqlite3

import pytest
from tests.chaos import harness

pytestmark = pytest.mark.chaos


def _store() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE audit_log (seq INTEGER, action TEXT, subject_ref TEXT)")
    conn.execute("CREATE TABLE metrics (metric_id TEXT, payload_json TEXT)")
    conn.execute("CREATE TABLE findings (finding_id TEXT, payload_json TEXT)")
    return conn


def test_the_evidence_id_check_reads_a_replaced_metric_and_a_replaced_finding() -> None:
    conn = _store()
    conn.execute("INSERT INTO metrics VALUES ('M-1', ?)", (json.dumps({"input_ev_ids": ["EV-1"]}),))
    conn.execute("INSERT INTO findings VALUES ('F-1', ?)", (json.dumps({"ev_ids": ["EV-2"]}),))
    conn.execute("INSERT INTO audit_log VALUES (1, 'RECORD_REPLACED', 'metrics:M-1')")
    conn.execute("INSERT INTO audit_log VALUES (2, 'RECORD_REPLACED', 'findings:F-1')")
    assert harness.replaced_ev_ids(conn) == {
        "metrics:M-1": ("EV-1",),
        "findings:F-1": ("EV-2",),
    }


@pytest.mark.parametrize("ref", ["messages:X", "metrics", "metrics:M-404"])
def test_the_evidence_id_check_fails_instead_of_passing_on_what_it_cannot_read(ref: str) -> None:
    conn = _store()
    conn.execute("INSERT INTO metrics VALUES ('M-1', ?)", (json.dumps({"input_ev_ids": []}),))
    conn.execute("INSERT INTO audit_log VALUES (1, 'RECORD_REPLACED', ?)", (ref,))
    with pytest.raises(AssertionError):
        harness.replaced_ev_ids(conn)
