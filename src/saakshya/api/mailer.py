"""Sends one plain mail over an encrypted connection with a checked certificate. Python's standard library only.

The settings come from a file outside the repository (`SAAKSHYA_SECRETS_FILE`) that only its owner may read. Only the
test addresses in `SAAKSHYA_MAIL_ALLOWED` get a mail. Nothing here logs an address, a text or the password, and no error
text of a mail server leaves this module: the caller gets one word."""

from __future__ import annotations

import os
import re
import smtplib
import ssl
import stat
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.policy import SMTP
from email.utils import formatdate, make_msgid
from typing import Final, Literal

from saakshya.api.schemas import EMAIL

Problem = Literal["NOT_SET_UP", "FILE_OPEN"]
Outcome = Literal["SENT", "NOT_SENT", "UNSURE", "ACCOUNT", "SERVER", "NOT_ALLOWED", "NOT_SET_UP", "FILE_OPEN"]  # fmt: skip
_PREFIX: Final = "SAAKSHYA_MAIL_"
_LINE_BREAK: Final = re.compile(r"[\r\n\v\f\x1c-\x1e\x85\u2028\u2029\0]")


@dataclass(frozen=True)
class _Settings:
    host: str
    port: int
    user: str
    password: str = field(repr=False)
    sender: str
    allowed: frozenset[str] = field(repr=False)


class Mailer:
    def __init__(self, path: str | None, *, wait_s: float = 15) -> None:
        self._path = path
        self._wait_s = wait_s

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Mailer:
        return cls((os.environ if environ is None else environ).get("SAAKSHYA_SECRETS_FILE"))

    def _read(self) -> _Settings | Problem:
        """Read again for each use, so a corrected file works at once."""
        if not self._path:
            return "NOT_SET_UP"
        try:
            with open(self._path, encoding="utf-8") as file:
                if stat.S_IMODE(os.fstat(file.fileno()).st_mode) & 0o077:
                    return "FILE_OPEN"
                lines = file.read().splitlines()
        except (OSError, UnicodeDecodeError):
            return "NOT_SET_UP"
        pairs = (line.partition("=") for line in lines if not line.lstrip().startswith("#"))
        found = {k.strip(): v.strip().strip("\"'") for k, _, v in pairs}
        host, port, user, password, sender = (
            found.get(_PREFIX + name, "") for name in ("HOST", "PORT", "USER", "PASSWORD", "FROM")
        )
        if not (host and user and password and re.fullmatch(EMAIL, sender) and re.fullmatch(r"[0-9]{1,5}", port)):  # fmt: skip
            return "NOT_SET_UP"
        allowed = (a.strip().casefold() for a in found.get(_PREFIX + "ALLOWED", "").split(","))
        return _Settings(
            host, int(port), user, password, sender, frozenset(a for a in allowed if a)
        )

    def problem(self) -> Problem | None:
        done = self._read()
        return done if isinstance(done, str) else None

    def may_send_to(self, to: str) -> bool:
        done = self._read()
        return not isinstance(done, str) and to.casefold() in done.allowed

    def send(self, to: str, subject: str, text: str) -> Outcome:
        if _LINE_BREAK.search(to) or _LINE_BREAK.search(subject):
            raise ValueError("a line break in an address or a subject")
        settings = self._read()
        if isinstance(settings, str):
            return settings
        if to.casefold() not in settings.allowed or not re.fullmatch(EMAIL, to):
            return "NOT_ALLOWED"
        mail = EmailMessage(policy=SMTP)
        mail["From"], mail["To"], mail["Subject"] = settings.sender, to, subject
        mail["Date"] = formatdate()
        mail["Message-ID"] = make_msgid(domain=settings.sender.partition("@")[2])
        mail.set_content(text)
        try:
            return self._deliver(settings, to, mail.as_bytes())
        except smtplib.SMTPAuthenticationError:
            return "ACCOUNT"
        except (smtplib.SMTPNotSupportedError, ssl.SSLError):
            return "SERVER"  # it can't encrypt, or its certificate is not the right one
        except UnicodeError:  # a name or password that this mail protocol can't carry
            return "ACCOUNT"
        except (OSError, smtplib.SMTPException):
            return "NOT_SENT"

    def _deliver(self, s: _Settings, to: str, raw: bytes) -> Outcome:
        """Anything that breaks before the text is handed over is an error; after that nobody can know."""
        context = ssl.create_default_context()
        end = time.monotonic() + self._wait_s
        # the name we greet with is not the name of this computer
        name = s.sender.partition("@")[2]
        server: smtplib.SMTP = (
            smtplib.SMTP_SSL(s.host, s.port, name, timeout=self._wait_s, context=context)
            if s.port == 465
            else smtplib.SMTP(s.host, s.port, name, timeout=self._wait_s)
        )
        try:
            if s.port != 465:
                server.starttls(context=context)
            self._left(server, end)
            server.login(s.user, s.password)
            self._left(server, end)
            if server.mail(s.sender)[0] != 250 or server.rcpt(to)[0] not in (250, 251):
                return "NOT_SENT"
            assert server.sock is not None
            server.sock.settimeout(self._wait_s)
            try:
                return "SENT" if server.data(raw)[0] == 250 else "NOT_SENT"
            except smtplib.SMTPDataError:  # the server refused before it got the text
                return "NOT_SENT"
            except (OSError, smtplib.SMTPException):
                return "UNSURE"
        finally:
            server.close()

    @staticmethod
    def _left(server: smtplib.SMTP, end: float) -> None:
        """All steps before the text share one waiting time."""
        left = end - time.monotonic()
        if left <= 0 or server.sock is None:
            raise TimeoutError
        server.sock.settimeout(left)


__all__ = ["Mailer", "Outcome", "Problem"]
