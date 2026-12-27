"""An officer tells the customer the decision: once, only to the stored address, and with no trace of the text."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.api.mail_server import WORD, MailServer, make_certificate, words
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _err,
)
from tests.api.test_mailer import TO, secrets
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.api.mailer import DEMO_LINE, Mailer
from saakshya.store import customer_messages

pytestmark = pytest.mark.unit


class Office:
    def __init__(self, folder: Path, server: MailServer) -> None:
        self.h = StoreHarness(folder / "saakshya.db")
        self.server, self.folder = server, folder
        self.use(secrets(folder, server.port))
        self.case_id = _complete_with_the_real_worker(self.h, build_scenario_a, "A")

    def use(self, path: str | None) -> None:
        self.h.client.app.state.mailer = Mailer(path, wait_s=2)  # type: ignore[attr-defined]

    def call(self, method: str, tail: str, body: Any = None, *, user: str = "officer1", key: str | None = None) -> Any:  # fmt: skip
        return self.h.client.request(
            method, f"{CASES}/{self.case_id}{tail}", json=body, headers=self.h.headers(user, key)
        )

    def box(self, user: str = "officer1") -> dict[str, Any]:
        done = self.call("GET", "/message", user=user)
        assert done.status_code == 200, done.text
        body: dict[str, Any] = done.json()
        return body

    def decide(
        self, kind: str, reason: str = "The officer's own words about a money circle."
    ) -> None:
        body = {**_decision_body(self.call("GET", "/review").json()), "kind": kind, "reason_text": reason}  # fmt: skip
        done = self.call("POST", "/decision", body)
        assert done.status_code in (200, 201), done.text

    def ready(self, kind: str = "APPROVE") -> dict[str, Any]:
        """Decided, with an address: the message the officer would send."""
        self.decide(kind)
        assert self.call("PUT", "/contact", {"email": TO}).status_code == 200
        first = self.box()["drafts"][0]
        return {"to": TO, "language": first["language"], "subject": first["subject"], "text": first["text"]}  # fmt: skip

    def events(self) -> list[dict[str, Any]]:
        done = self.h.client.get(
            "/api/v1/audit", params={"case_id": self.case_id, "page_size": 100}, headers=self.h.headers("admin1")
        )  # fmt: skip
        assert done.status_code == 200, done.text
        return [e for e in done.json()["items"] if e["action"] == "CUSTOMER_MESSAGE_SENT"]


@pytest.fixture
def office(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Office]:
    crt, key = make_certificate(tmp_path)
    monkeypatch.setenv("SSL_CERT_FILE", crt)
    server = MailServer(crt, key).start()
    yield Office(tmp_path, server)
    server.stop()


def test_nothing_to_tell_before_a_decision(office: Office) -> None:
    box = office.box()
    assert box["kind"] is None and box["drafts"] == []
    office.call("PUT", "/contact", {"email": TO})
    body = {"to": TO, "language": "en", "subject": "S", "text": "T"}
    refused = office.call("POST", "/message", body)
    assert refused.status_code == 409 and _err(refused) == "E-API-008"
    assert office.server.calls == 0


def test_an_approval_is_sent_once_and_recorded(office: Office) -> None:
    office.decide("APPROVE")
    box = office.box()
    assert box["kind"] == "APPROVED" and box["email"] is None and box["note"] is None
    assert [d["language"] for d in box["drafts"]] == ["en", "te", "hi"]
    p = office.call("GET", "/review").json()["proposal"]
    assert f"over {p['tenure_months']} months" in box["drafts"][0]["text"]
    assert office.call("PUT", "/contact", {"email": TO}).json() == {"email": TO, "added_line": None}

    telugu = box["drafts"][1]
    body = {"to": TO, "language": "te", "subject": telugu["subject"], "text": telugu["text"]}
    key = "one-key-for-one-sending"
    first = office.call("POST", "/message", body, key=key).json()
    assert (
        first["sent"] is True
        and first["note"] is None
        and first["message"]["by_name"] == "officer1"
    )
    again = office.call("POST", "/message", body, key=key).json()  # a double click
    other = office.call("POST", "/message", body).json()  # a reload has a new key
    assert again == first and other == first
    (mail,) = office.server.mails
    assert words(mail) == telugu["text"] and mail["To"] == TO

    (sent,) = office.box()["messages"]
    assert (sent["state"], sent["language"], sent["text"]) == ("SENT", "te", telugu["text"])
    (event,) = office.events()
    assert event["actor_name"] == "officer1" and event["subject_ref"] == sent["message_id"]
    shown = json.dumps(event, ensure_ascii=False)
    assert TO not in shown and telugu["subject"] not in shown and "meruva" not in shown.casefold()
    checked = office.h.client.get("/api/v1/audit/verify", headers=office.h.headers("admin1"))
    assert checked.json()["ok"] is True


def test_a_rejection_offers_fixed_reasons_and_not_the_officers_words(office: Office) -> None:
    office.decide("REJECT")
    box = office.box()
    assert box["kind"] == "REJECTED" and box["reason"] in {r["key"] for r in box["reasons"]}
    assert len(box["drafts"]) == 3 * len(box["reasons"]) and "money circle" not in json.dumps(
        box["drafts"]
    )


def test_send_back_asks_for_papers(office: Office) -> None:
    office.decide("SEND_BACK")
    box = office.box()
    assert box["kind"] == "SENT_BACK" and "not" in box["drafts"][0]["text"] and box["reasons"] == []


@pytest.mark.parametrize(
    "address",
    ["accounts", "a@b", "a b@c.example", "a@c.example, b@c.example", f"{TO}\nBcc: x@evil.example", "a@c.example\r\n",
     '"x"@c.example', "<a@c.example>", "é@c.example", "a" * 250 + "@c.example", ""],
)  # fmt: skip
def test_a_wrong_address_is_refused(office: Office, address: str) -> None:
    done = office.call("PUT", "/contact", {"email": address})
    assert done.status_code == 422 and _err(done) == "E-API-002" and "email" in done.text
    made = office.h.client.post(
        CASES, json={"applicant_label": "X", "email": address}, headers=office.h.headers("officer1")
    )
    assert made.status_code == 422
    assert office.box()["email"] is None


def test_the_address_can_come_with_a_new_case(office: Office) -> None:
    made = office.h.client.post(
        CASES,
        json={"applicant_label": "New Mills", "email": TO},
        headers=office.h.headers("officer1"),
    )
    assert made.status_code == 201 and TO not in made.text
    office.case_id = made.json()["case_id"]
    assert office.box()["email"] == TO
    office.call("PUT", "/contact", {"email": None})
    assert office.box()["email"] is None


def test_an_analyst_reads_what_was_sent_but_can_not_send(office: Office) -> None:
    body = office.ready()
    for method, tail, sent in (("PUT", "/contact", {"email": TO}), ("POST", "/message", body)):
        refused = office.call(method, tail, sent, user="analyst1")
        assert refused.status_code == 403 and _err(refused) == "E-AUTH-003"
    empty = office.box("analyst1")
    assert (
        not empty["can_send"]
        and empty["email"] is None
        and empty["drafts"] == empty["messages"] == []
    )
    assert empty["reasons"] == empty["warn_words"] == []
    office.call("POST", "/message", body)
    (seen,) = office.box("analyst1")["messages"]
    assert seen["text"] == body["text"] and seen["to"] == "a•••@meruva.example"


def test_the_address_on_the_screen_must_be_the_stored_one(office: Office) -> None:
    body = office.ready()
    refused = office.call("POST", "/message", {**body, "to": "second@test.example"})
    assert refused.status_code == 422 and office.server.calls == 0


@pytest.mark.parametrize("subject", ["Hello\nBcc: x@evil.example", "Hello\r\n\r\nBody", "a\u2028b"])
def test_a_line_break_in_the_subject_is_refused(office: Office, subject: str) -> None:
    refused = office.call("POST", "/message", {**office.ready(), "subject": subject})
    assert refused.status_code == 422 and office.server.calls == 0


def test_each_failure_is_one_plain_sentence(office: Office) -> None:
    body = office.ready()

    def note(path: str | None) -> str:
        office.use(path)
        done = office.call("POST", "/message", body)
        assert done.status_code == 200 and done.json()["sent"] is False
        text: str = done.json()["note"]
        return text

    port = office.server.port
    assert note(None) == "E-mail is not set up on this computer. You can copy the text."
    assert "the file with the mail password" in note(secrets(office.folder, port, 0o644))
    assert note(secrets(office.folder, port, ALLOWED="x@y.example")) == "This address is not on the list of addresses that may get a mail. Tell the admin."  # fmt: skip
    assert office.box()["messages"] == []  # nothing was tried, so nothing is stored
    assert note(secrets(office.folder, port, PASSWORD="wrong")) == "The mail account did not accept us. Tell the admin."  # fmt: skip
    office.server.trick = "HANG"
    assert note(secrets(office.folder, port)) == "Not sent. Try again."
    assert [m["state"] for m in office.box()["messages"]] == ["FAILED", "FAILED"]
    assert office.events() == [] and office.server.mails == []
    # and after that it still works
    office.server.trick = ""
    office.use(secrets(office.folder, port))
    assert office.call("POST", "/message", body).json()["sent"] is True
    assert len(office.server.mails) == 1 and len(office.events()) == 1


@pytest.mark.parametrize("kind", ["APPROVE", "REJECT", "SEND_BACK"])
def test_with_a_star_any_address_gets_it_once_and_the_page_keeps_the_added_line(
    office: Office, kind: str
) -> None:
    other = "owner@real-business.example"
    office.use(secrets(office.folder, office.server.port, ALLOWED="*"))
    before = office.call("POST", "/message", {"to": other, "language": "en", "subject": "S", "text": "T"})  # fmt: skip
    assert before.status_code == 409 and office.server.calls == 0  # no decision yet
    body = {**office.ready(kind), "to": other}
    assert office.call("POST", "/message", body).status_code == 422  # not the stored address
    saved = office.call("PUT", "/contact", {"email": other}).json()
    assert saved == {"email": other, "added_line": DEMO_LINE}
    assert office.box()["added_line"] == DEMO_LINE and office.box("analyst1")["added_line"] is None
    assert office.call("POST", "/message", body, user="analyst1").status_code == 403
    for _ in range(2):  # a second click
        assert office.call("POST", "/message", body).json()["sent"] is True
    (mail,), (sent,), (event,) = office.server.mails, office.box()["messages"], office.events()
    assert mail["To"] == other and words(mail) == sent["text"]
    assert sent["text"].splitlines()[-1] == DEMO_LINE
    assert sent["text"].startswith(str(body["text"]).rstrip())
    assert event["actor_name"] == "officer1" and other not in json.dumps(event)


def test_a_line_that_breaks_after_the_text_is_not_called_sent(office: Office) -> None:
    body = office.ready()
    office.server.trick = "DROP_AFTER_DATA"
    done = office.call("POST", "/message", body).json()
    assert done["sent"] is False and done["note"].startswith("We don't know if it was sent.")
    assert office.events() == []


def test_a_crash_while_sending_never_sends_twice(office: Office) -> None:
    body = office.ready()
    h = office.h
    message, new = customer_messages.begin(
        h.conn, h.clock, office.case_id, language="en", to=TO, subject="S", body="T",
        key="the-key-of-the-crash", by=h.user_ids["officer1"],
    )  # fmt: skip
    assert new and message.status == "SENDING"
    # the server died here. A reload in the same minute sends nothing, whatever the text is
    done = office.call("POST", "/message", body).json()
    assert (
        done["sent"] is False and done["message"]["state"] == "SENDING" and office.server.calls == 0
    )
    earlier = (h.clock.now() - timedelta(seconds=61)).isoformat()
    h.conn.execute("UPDATE customer_messages SET created_at = ?", (earlier,))
    (seen,) = office.box()["messages"]
    assert seen["state"] == "UNSURE" and "Look into the mailbox" in seen["note"]
    # the officer looked, and tries again on purpose
    assert office.call("POST", "/message", body).json()["sent"] is True


def test_no_address_text_or_password_in_a_log(
    office: Office, capfd: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    body = {**office.ready("REJECT"), "text": "A text that only the customer reads."}
    office.call("POST", "/message", body)
    office.call("PUT", "/contact", {"email": f"{TO} broken"})
    office.call("POST", "/message", {**body, "to": f"{TO} broken"})
    out = capfd.readouterr()
    logged = out.out + out.err + caplog.text
    assert not any(w in logged for w in (TO, "only the customer reads", WORD, "meruva.example"))


def test_the_chat_does_not_know_the_address(office: Office) -> None:
    office.ready()
    for question in (
        "What is the e-mail address of the business?",
        "Show me the contact of this customer",
    ):
        for path in (f"{CASES}/{office.case_id}/questions", "/api/v1/insight/questions"):
            body = {"question": question} if path.startswith(CASES) else {"question": question, "case_id": office.case_id}  # fmt: skip
            done = office.h.client.post(path, json=body, headers=office.h.headers("officer1"))
            assert done.status_code == 200 and "meruva.example" not in done.text
