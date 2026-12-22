"""The chaos harness's own checks, tried on a tiny store or a few strings (no worker, no kill,
no subprocess). Marked `unit`, so `make check` and the GitHub `check` run them: the guards the
chaos tests rely on are tested on every PR, not only when the chaos suite runs."""

from __future__ import annotations

import json
import logging
import sqlite3

import pytest
import structlog
from tests.chaos import harness

pytestmark = pytest.mark.unit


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


# ------------------------------------------------------------------------------ A6 (design note)


def test_a6_an_amount_is_searched_in_every_form_a_log_could_print_it() -> None:
    forms = harness.document_amounts([12_345_678])
    assert {"1,23,456.78", "123,456.78", "123456.78", "12345678"} <= forms


def test_a6_short_amounts_are_left_out_so_they_cannot_match_by_chance() -> None:
    assert harness.document_amounts([5_000]) == frozenset()  # every form is under 6 characters
    assert "500.00" in harness.document_amounts([50_000])  # 6 characters: kept


def test_a6_finds_a_narration_and_an_amount_in_a_log_line() -> None:
    narrations = frozenset({"NEFT CR SYN-PARTY-A INV 17"})
    amounts = harness.document_amounts([12_345_678])
    text = "worker.done job_id=J1 note='Rs 1,23,456.78 credited'\nNEFT CR SYN-PARTY-A INV 17"
    assert harness.document_text_in(text, narrations, amounts) == [
        "NEFT CR SYN-PARTY-A INV 17",
        "1,23,456.78",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "seq=112345678",  # a longer number that contains it
        "sha=e3b012345678ff",  # inside a hash
        "id=FND-12345678",  # glued to an id
        "t=2026-12-02T20:00:00.123456.78",  # inside a longer dotted run
    ],
)
def test_a6_an_amount_inside_a_longer_token_is_not_a_match(text: str) -> None:
    assert harness.document_text_in(text, frozenset(), harness.document_amounts([12_345_678])) == []


def test_a6_the_capture_holds_structlog_events_stdlib_logs_and_prints() -> None:
    with harness.captured() as out:
        structlog.get_logger("saakshya.orchestrator.worker").info("evt", amount="1,23,456.78")
        logging.getLogger("saakshya.other").warning("stdlib %s", "NEFT CR X")
        print("printed 9,87,654.32")
    text = out.getvalue()
    assert "1,23,456.78" in text and "NEFT CR X" in text and "9,87,654.32" in text
