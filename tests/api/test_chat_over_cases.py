"""The chat over the real store: PDF files through the real upload and the real worker, then questions over the API."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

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
    assert "The bank statement is missing" in why and "no grade" in why
    score = _said(desk, "cases with credit score below 800")
    assert "Sampurna Foods: credit score" in score and "Tungabhadra" not in score
    assert "No case" in _said(desk, "any case where cibil is below 300")
    assert "rejected by officer1" in _said(desk, "who rejected this and why", case_id=done)

    # "this case" is the open one, also when another case has the same business name
    twin = desk.h.create_case("Sampurna Foods")
    about = {c: _said(desk, "Tell me about this case", case_id=c) for c in (done, waits, twin)}
    assert "Sampurna Foods: " in about[done] and "rejected" in about[done]
    assert "The owner did not answer." in about[done]
    assert "Tungabhadra Oils: " in about[waits] and "bank statement" in about[waits].lower()
    assert "Sampurna Foods: " in about[twin] and "rejected" not in about[twin]

    # an analyst reads the same cases as an officer, and gets the same answers: nothing more and nothing less
    for question in ("who rejected which case and when", "which documents are missing most often", "how long does the analysis take"):  # fmt: skip
        assert _said(desk, question, "analyst1") == _said(desk, question)


def test_hetu_explains_a_real_case_and_remembers_what_it_said(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    case_id = desk.h.create_case("Sampurna Foods")
    for file in lab.make(lab.Choice("circle", business="Sampurna Foods", seed=3))[0]:
        desk.send(case_id, file)
    desk.run(case_id)

    def ask(question: str, after: str = "") -> dict[str, Any]:
        done = desk.post(case_id, "/questions", {"question": question, "after": after or None})
        assert done.status_code == 200, done.text
        body: dict[str, Any] = done.json()
        return body

    def text(body: dict[str, Any]) -> str:
        return " ".join(x["text"] for x in body["lines"])

    why = ask("Why is it blocked?")
    assert "Money went in a circle" in text(why) and "Nobody can approve this loan." in text(why)
    assert (len(why["lines"]), len(why["next"]), why["about"]) == (4, 2, "Why is it blocked?")
    rows = ask("show me the rows", why["about"])
    assert {r["ev_id"] for r in rows["rows"]} == set(why["lines"][0]["ev_ids"])
    dates = text(ask("which date?", rows["about"]))
    assert all(str(int(r["date"][-2:])) in dates for r in rows["rows"])
    assert ask("which date?")["how"] == "ASKS"

    assert "Sampurna Foods (" in text(ask("who is the owner of this shop"))
    number = text(ask("account number enti"))
    assert re.search(r"X{4,}\d{4}", number) and not re.search(r"\d{5,}", number)
    assert "If sales fall by 10%" in text(ask("can they repay if sales fall"))
    assert "Nothing was found in the" in text(ask("did any page look edited"))
    # the round button gives the same answer for this case
    assert _said(desk, "why is it blocked", case_id=case_id) == text(why)
