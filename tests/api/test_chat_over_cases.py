"""The chat over the real store: PDF files through the real upload and the real worker, then questions over the API."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import Desk
from tests.api.test_lifecycle_services import _decision_body

from saakshya.orchestrator import ingestion_wiring, main

pytestmark = pytest.mark.unit
ASK = "/api/v1/insight/questions"


def _said(desk: Desk, question: str, who: str = "officer1", case_id: str | None = None) -> str:
    resp = desk.h.client.post(
        ASK, json={"question": question, "case_id": case_id}, headers=desk.h.headers(who)
    )
    assert resp.status_code == 200, resp.text
    return " ".join(line["text"] for line in resp.json()["lines"])


def test_answers_over_all_cases_come_from_what_is_stored(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    done = desk.h.create_case("Sampurna Foods")
    for file in lab.make(lab.Choice("none", business="Sampurna Foods", seed=3))[0]:
        desk.send(done, file)
    packet = desk.run(done)
    reject = _decision_body(packet, "REJECT", "The owner did not answer.")
    assert desk.post(done, "/decision", reject).status_code == 200

    waits = desk.h.create_case("Tungabhadra Oils")
    for file in lab.make(lab.Choice("none", business="Tungabhadra Oils", seed=4))[0]:
        if file.slot != "BANK_STATEMENT":
            desk.send(waits, file)
    desk.h.start_run(waits)
    port = ingestion_wiring.ingest_port_from_env(desk.h.conn, desk.h.clock, desk.env)
    main.serve(desk.h.conn, desk.h.clock, main.prepare(), until_idle=True, worker_id="w", ingest=port)  # fmt: skip

    who = _said(desk, "who rejected which case and when")
    assert "Sampurna Foods: rejected by officer1 on" in who and "The owner did not answer." in who
    assert "Tungabhadra" not in who
    assert "Bank statement: missing in 1 case" in _said(desk, "which documents are missing most often")  # fmt: skip
    why = _said(desk, "tungabhadra oils enduku stop ayindi")
    assert "waiting for documents: bank statement" in why
    score = _said(desk, "cases with credit score below 800")
    assert "Sampurna Foods: credit score" in score and "Tungabhadra" not in score
    assert "No case" in _said(desk, "any case where cibil is below 300")
    assert "rejected by officer1" in _said(desk, "who rejected this and why", case_id=done)

    # an analyst reads the same cases as an officer, and gets the same answers: nothing more and nothing less
    for question in ("who rejected which case and when", "which documents are missing most often", "how long does the analysis take"):  # fmt: skip
        assert _said(desk, question, "analyst1") == _said(desk, question)
