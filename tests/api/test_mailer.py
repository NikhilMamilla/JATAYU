"""The mail goes out once, encrypted, to a test address, or the officer reads in one plain sentence why it did not."""

from __future__ import annotations

import socket
from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.api.mail_server import USER, WORD, MailServer, Trick, make_certificate, words

from saakshya.api.mailer import DEMO_LINE, Mailer
from saakshya.assistant.letters import draft

pytestmark = pytest.mark.unit
TO = "accounts@meruva.example"


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[MailServer]:
    crt, key = make_certificate(tmp_path)
    monkeypatch.setenv("SSL_CERT_FILE", crt)
    done = MailServer(crt, key).start()
    yield done
    done.stop()


def secrets(folder: Path, port: int, mode: int = 0o600, **other: str) -> str:
    values = {"HOST": "127.0.0.1", "PORT": str(port), "USER": USER, "PASSWORD": WORD, "FROM": USER,
              "ALLOWED": f"{TO}, second@test.example", **other}  # fmt: skip
    path = folder / "secrets.env"
    path.write_text(
        "# my own file\n" + "".join(f"SAAKSHYA_MAIL_{k}={v}\n" for k, v in values.items())
    )
    path.chmod(mode)
    return str(path)


@pytest.mark.parametrize("lang", ["en", "te", "hi"])
def test_one_correct_mail_in_each_language(server: MailServer, tmp_path: Path, lang: str) -> None:
    subject, text = draft("REJECTED", lang, "Meruva Textiles", reason="STATEMENT")  # type: ignore[arg-type]
    assert Mailer(secrets(tmp_path, server.port)).send(TO, subject, text) == "SENT"
    (mail,), (to,) = server.mails, server.receivers
    assert to == [TO] and mail["To"] == TO and mail["From"] == USER and mail["Subject"] == subject
    assert words(mail) == text
    assert not mail.is_multipart() and mail.get_content_type() == "text/plain"
    assert mail["Cc"] is None and mail["Bcc"] is None
    assert socket.gethostname() not in mail.as_string()
    # nothing but the greeting is said before the line is encrypted
    assert [w.split(" ")[0].upper() for w in server.in_clear] == ["EHLO", "STARTTLS"]


def test_only_a_test_address_gets_a_mail(server: MailServer, tmp_path: Path) -> None:
    mailer = Mailer(secrets(tmp_path, server.port))
    assert mailer.send("owner@real-business.example", "S", "T") == "NOT_ALLOWED"
    assert mailer.send("ACCOUNTS@meruva.example", "S", "T") == "SENT"  # capitals do not matter
    assert server.calls == 1


def test_an_empty_list_of_test_addresses_allows_nobody(server: MailServer, tmp_path: Path) -> None:
    assert Mailer(secrets(tmp_path, server.port, ALLOWED="")).send(TO, "S", "T") == "NOT_ALLOWED"
    assert server.calls == 0


@pytest.mark.parametrize("allowed", ["*", f"{TO}, *", "*,second@test.example"])
def test_a_star_lets_any_valid_address_get_a_mail_that_says_it_is_a_demo(
    server: MailServer, tmp_path: Path, allowed: str
) -> None:
    mailer = Mailer(secrets(tmp_path, server.port, ALLOWED=allowed))
    other = "Owner@Real-Business.example"
    assert mailer.may_send_to(other) and mailer.added_line(other) == DEMO_LINE
    assert mailer.send(other, "S", "Dear Meruva,\n\nThank you.\n") == "SENT"
    assert server.receivers == [[other]]
    assert words(server.mails[0]) == f"Dear Meruva,\n\nThank you.\n\n{DEMO_LINE}"
    assert DEMO_LINE == "This is a student demo with made-up data. It is not a real loan decision."
    for wrong in ("*", "nobody", "a@b", "a b@c.example", "x@c.example, y@c.example", "é@c.example"):
        assert not mailer.may_send_to(wrong) and mailer.send(wrong, "S", "T") == "NOT_ALLOWED"
    with pytest.raises(ValueError, match="line break"):
        mailer.send(f"{other}\nBcc: x@evil.example", "S", "T")
    assert server.calls == 1


def test_an_address_listed_by_name_gets_the_text_as_it_is(
    server: MailServer, tmp_path: Path
) -> None:
    mailer = Mailer(secrets(tmp_path, server.port, ALLOWED=f"*, {TO}"))
    assert mailer.added_line(TO.upper()) is None and mailer.send(TO.upper(), "S", "T") == "SENT"
    assert words(server.mails[0]) == "T"


@pytest.mark.parametrize("allowed", ["*@real-business.example", "**", "a*", "", " , "])
def test_only_a_star_of_its_own_opens_the_list(
    server: MailServer, tmp_path: Path, allowed: str
) -> None:
    mailer = Mailer(secrets(tmp_path, server.port, ALLOWED=allowed))
    assert mailer.send("owner@real-business.example", "S", "T") == "NOT_ALLOWED"
    assert mailer.added_line("owner@real-business.example") is None and server.calls == 0


def test_not_set_up(tmp_path: Path) -> None:
    empty = tmp_path / "empty.env"
    empty.write_text("SAAKSHYA_MAIL_HOST=\n")
    empty.chmod(0o600)
    for path in (
        None,
        "",
        str(tmp_path / "not-there.env"),
        str(empty),
        secrets(tmp_path, 0, PORT="x"),
    ):
        mailer = Mailer(path)
        assert mailer.problem() == "NOT_SET_UP" and mailer.send(TO, "S", "T") == "NOT_SET_UP"


@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o620])
def test_a_file_that_others_can_read_is_not_used(
    server: MailServer, tmp_path: Path, mode: int
) -> None:
    mailer = Mailer(secrets(tmp_path, server.port, mode))
    assert mailer.problem() == "FILE_OPEN" and mailer.send(TO, "S", "T") == "FILE_OPEN"
    assert server.calls == 0


def test_a_wrong_password(server: MailServer, tmp_path: Path) -> None:
    assert Mailer(secrets(tmp_path, server.port, PASSWORD="wrong")).send(TO, "S", "T") == "ACCOUNT"
    assert Mailer(secrets(tmp_path, server.port, PASSWORD="पासवर्ड")).send(TO, "S", "T") == "ACCOUNT"
    assert server.mails == []


def test_no_connection(tmp_path: Path) -> None:
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    assert Mailer(secrets(tmp_path, port)).send(TO, "S", "T") == "NOT_SENT"
    assert (
        Mailer(secrets(tmp_path, port, HOST="no-such-host.invalid")).send(TO, "S", "T")
        == "NOT_SENT"
    )


def test_a_server_that_never_answers(server: MailServer, tmp_path: Path) -> None:
    server.trick = "HANG"
    assert Mailer(secrets(tmp_path, server.port), wait_s=0.3).send(TO, "S", "T") == "NOT_SENT"


def test_a_server_that_does_not_encrypt_gets_no_password(
    server: MailServer, tmp_path: Path
) -> None:
    server.trick = "NO_TLS"
    assert Mailer(secrets(tmp_path, server.port)).send(TO, "S", "T") == "SERVER"
    assert server.mails == [] and not any("AUTH" in w for w in server.in_clear)


def test_a_server_with_an_unknown_certificate(
    server: MailServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SSL_CERT_FILE")
    assert Mailer(secrets(tmp_path, server.port)).send(TO, "S", "T") == "SERVER"
    assert server.mails == []


@pytest.mark.parametrize(
    ("trick", "says"), [("REFUSE_DATA", "NOT_SENT"), ("DROP_AFTER_DATA", "UNSURE")]
)
def test_a_break_at_the_end(server: MailServer, tmp_path: Path, trick: Trick, says: str) -> None:
    server.trick = trick
    assert Mailer(secrets(tmp_path, server.port), wait_s=2).send(TO, "S", "T") == says


@pytest.mark.parametrize(
    "subject", ["Hi\nBcc: x@evil.example", "Hi\rBcc: x@evil.example", "a\r\n\r\nb"]
)
def test_a_line_break_adds_no_header(server: MailServer, tmp_path: Path, subject: str) -> None:
    with pytest.raises(ValueError, match="line break"):
        Mailer(secrets(tmp_path, server.port)).send(TO, subject, "T")
    with pytest.raises(ValueError, match="line break"):
        Mailer(secrets(tmp_path, server.port, ALLOWED=TO)).send(
            f"{TO}\nBcc: x@evil.example", "S", "T"
        )
    assert server.calls == 0


def test_a_text_that_looks_like_mail_commands_stays_text(
    server: MailServer, tmp_path: Path
) -> None:
    text = "Hello\n.\nRCPT TO:<x@evil.example>\nBcc: x@evil.example"
    assert Mailer(secrets(tmp_path, server.port)).send(TO, "S", text) == "SENT"
    assert server.receivers == [[TO]] and words(server.mails[0]) == text


def test_nothing_shows_the_password(
    tmp_path: Path, server: MailServer, capfd: pytest.CaptureFixture[str]
) -> None:
    mailer = Mailer(secrets(tmp_path, server.port, PASSWORD="another-made-up-word"))
    mailer.send(TO, "The subject", "The text")
    out = capfd.readouterr()
    shown = out.out + out.err + repr(mailer) + repr(vars(mailer)) + repr(mailer._read())
    assert not any(w in shown for w in ("another-made-up-word", TO, "The subject", "The text"))
