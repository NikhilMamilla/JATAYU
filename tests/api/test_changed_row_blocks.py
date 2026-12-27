"""A changed bank statement stops the loan: PDF files through the real upload, the real worker and the real API."""

from __future__ import annotations

import hashlib
import random
import re
from pathlib import Path
from typing import Any

import pytest
from synthetic.lab import make as lab
from tests.api.test_lifecycle_services import CASES, StoreHarness, _decision_body, _err

from saakshya.assistant.brief import build_brief
from saakshya.assistant.letters import draft
from saakshya.contracts.enums import DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.orchestrator import ingestion_wiring, main

pytestmark = pytest.mark.unit

BUSINESS = "Sampurna Foods"


class Desk:
    def __init__(self, tmp_path: Path) -> None:
        self.h = StoreHarness(tmp_path / "saakshya.db")
        self.env = {
            "SAAKSHYA_DB_PATH": self.h.db_path,
            "SAAKSHYA_ORIGINALS_DIR": str(tmp_path / "originals"),
        }
        uploads = ingestion_wiring.upload_service_from_env(self.env, self.h.clock)
        assert uploads is not None
        self.uploads = uploads

    def send(self, case_id: str, file: lab.File) -> None:
        bank = file.holder and BankSlot.parse(
            role=file.role or "APPLICANT",
            account_type="CURRENT",
            holder=file.holder,
            bank_ifsc="SYNT0000001",
        )
        session = self.uploads.create_session(
            case_id=case_id,
            slot=DocType(file.slot),
            expected_size_bytes=len(file.pdf),
            expected_sha256=hashlib.sha256(file.pdf).hexdigest(),
            actor_user_id="u-officer",
            bank_slot=bank or None,
        )
        size = session.chunk_size_bytes
        for index in range(session.chunk_count):
            piece = file.pdf[index * size : (index + 1) * size]
            self.uploads.accept_chunk(
                session.session_id, index, piece, hashlib.sha256(piece).hexdigest()
            )
        self.uploads.finalise(session.session_id, actor_user_id="u-officer", request_id="req-up")

    def run(self, case_id: str) -> dict[str, Any]:
        self.h.start_run(case_id)
        port = ingestion_wiring.ingest_port_from_env(self.h.conn, self.h.clock, self.env)
        main.serve(
            self.h.conn, self.h.clock, main.prepare(), until_idle=True, worker_id="w", ingest=port
        )
        return self.get(case_id, "/review")

    def get(self, case_id: str, tail: str) -> dict[str, Any]:
        resp = self.h.client.get(f"{CASES}/{case_id}{tail}", headers=self.h.headers("officer1"))
        assert resp.status_code == 200, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def post(self, case_id: str, tail: str, body: dict[str, Any], who: str = "officer1") -> Any:
        return self.h.client.post(
            f"{CASES}/{case_id}{tail}", json=body, headers=self.h.headers(who)
        )


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def _fresh_statement(monkeypatch: pytest.MonkeyPatch, seed: int) -> lab.File:
    """The same statement as the changed one, with the number as the bank printed it."""
    drawn = lab._statement

    def honest(
        r: random.Random, rows: list[lab.Row], holder: str, extra: int = 0
    ) -> tuple[bytes, str]:
        return drawn(r, rows, holder, 0)

    with monkeypatch.context() as patch:
        patch.setattr(lab, "_statement", honest)
        files, _ = lab.make(lab.Choice("edit", business=BUSINESS, seed=seed))
    return next(f for f in files if f.slot == "BANK_STATEMENT")


@pytest.mark.parametrize("seed", [1, 2])
def test_a_changed_row_blocks_until_a_fresh_statement_is_read(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, seed: int
) -> None:
    case_id = desk.h.create_case(BUSINESS)
    for file in lab.make(lab.Choice("edit", business=BUSINESS, seed=seed))[0]:
        desk.send(case_id, file)
    packet = desk.run(case_id)
    (hard,) = [o for o in packet["objections"] if o["blocker_class"] == "HARD"]
    assert hard["code"] == "CHK_CONTRADICTION" and packet["blocking"]["open_hard"] == 1

    # nobody can answer it, and nobody can approve, also not with a request of their own
    answer = {"answer_text": "The owner says it is a printing mistake."}
    refused = desk.post(case_id, f"/objections/{hard['objection_id']}/answer", answer)
    assert refused.status_code == 409 and _err(refused) == "E-DEC-005", refused.text
    refused = desk.post(case_id, "/decision", _decision_body(packet), "officer2")
    assert refused.status_code == 409 and _err(refused) == "E-DEC-002"
    assert desk.h.count("decisions", case_id) == 0

    # the words: the memo recommends nothing, and nothing claims a hard rule failed
    memo = " ".join(s["text"] for s in packet["cam"]["sentences"])
    assert "It is not a recommendation" in memo and "hard rule did not pass" not in memo
    assert "bank statement" in memo and "CHK_" not in memo and "STATEMENT_" not in memo
    brief = build_brief(desk.get(case_id, ""), desk.get(case_id, "/workflow"), packet)
    letter = draft("SENT_BACK", "en", BUSINESS, papers=brief.papers)[1]
    assert "Your bank statement again" in letter
    for word in ("add up", "change", "wrong", "found", "check", "fraud", "edit"):
        assert not re.search(rf"\b{word}", letter.lower()), word

    # the first page and the chat give the same reason
    seen = desk.h.client.get("/api/v1/engine/desk", headers=desk.h.headers("officer1")).json()
    assert [(c["blocked"], c["why"]) for c in seen["waiting"]] == [(True, "STATEMENT")]
    asked = desk.post(case_id, "/questions", {"question": "Why is it blocked?"}).json()
    said = " ".join(line["text"] for line in asked["lines"])
    assert "bank statement does not add up" in said and "hard rule" not in said.lower()

    # the way to a yes: the real rows are rebuilt to the stored grade, and the paper is what is missing
    way = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/way", headers=desk.h.headers("officer1")
    ).json()
    assert way["verdict"] == "PAPERS" and "does not add up" in way["steps"][0]["text"]
    assert way["then"].endswith("the grade is A and the full ₹20,00,000 fits.")
    assert not any(s["text"] in letter or s["todo"] in letter for s in way["steps"])

    # sent back, a fresh statement, a new run
    back = _decision_body(packet, "SEND_BACK", "Please send a fresh statement from the bank.")
    assert desk.post(case_id, "/decision", back).status_code == 200
    desk.send(case_id, _fresh_statement(monkeypatch, seed))
    again = desk.run(case_id)
    assert again["run_no"] == 2 and again["blocking"]["open_hard"] == 0
    assert "BALANCE_BREAK" not in {f["code"] for f in again["findings"]}
