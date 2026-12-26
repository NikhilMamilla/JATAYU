"""A stand-in mail server for the tests: it speaks just enough SMTP on 127.0.0.1 and keeps what it gets.
Its certificate is made when the test starts and is never stored in the repository. No real mail is ever sent."""

from __future__ import annotations

import base64
import datetime as dt
import ipaddress
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

USER, WORD = "desk@bank.example", "made-up-word-1"
Trick = Literal["", "NO_TLS", "REFUSE_DATA", "HANG", "DROP_AFTER_DATA"]


def make_certificate(folder: Path) -> tuple[str, str]:
    """(certificate, private key) for 127.0.0.1, signed by itself."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, f"stand-in server {folder.name}")])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=2))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]), False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
        .sign(key, hashes.SHA256())
    )  # fmt: skip
    pem = serialization.Encoding.PEM
    crt, own = folder / "stand-in.crt", folder / "stand-in.key"
    crt.write_bytes(cert.public_bytes(pem))
    own.write_bytes(
        key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return str(crt), str(own)


def words(mail: EmailMessage) -> str:
    """The text as the customer reads it: a mail ends its lines with CR LF."""
    text: str = mail.get_content()
    return text.replace("\r\n", "\n").strip()


@dataclass
class MailServer:
    crt: str
    key: str
    trick: Trick = ""
    port: int = 0
    mails: list[EmailMessage] = field(default_factory=list)
    receivers: list[list[str]] = field(default_factory=list)
    calls: int = 0
    in_clear: list[str] = field(default_factory=list)
    """What the client said before the line was encrypted."""

    def start(self) -> MailServer:
        self._sock = socket.create_server(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()
        return self

    def stop(self) -> None:
        self._sock.close()

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                return
            self.calls += 1
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    def _talk(self, conn: socket.socket) -> None:
        try:
            self._session(conn)
        except (OSError, ssl.SSLError):
            pass  # the client hung up: that is what some tests want
        finally:
            conn.close()

    def _session(self, conn: socket.socket) -> None:
        if self.trick == "HANG":
            time.sleep(3)
            return
        safe = False
        to: list[str] = []
        conn.sendall(b"220 ready\r\n")
        lines = conn.makefile("rb")
        while line := lines.readline():
            word = line.decode().strip()
            if not safe:
                self.in_clear.append(word)
            verb = word.split(" ")[0].upper()
            if verb == "EHLO":
                more = "AUTH PLAIN" if safe or self.trick == "NO_TLS" else "STARTTLS"
                conn.sendall(f"250-hello\r\n250 {more}\r\n".encode())
            elif verb == "STARTTLS":
                conn.sendall(b"220 go\r\n")
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
                context.load_cert_chain(self.crt, self.key)
                conn = context.wrap_socket(conn, server_side=True)
                lines, safe = conn.makefile("rb"), True
            elif verb == "AUTH":
                ok = base64.b64decode(word.split(" ")[2]) == f"\0{USER}\0{WORD}".encode()
                conn.sendall(b"235 welcome\r\n" if ok else b"535 5.7.8 not accepted\r\n")
            elif verb == "RCPT":
                to.append(word[word.index("<") + 1 : word.index(">")])
                conn.sendall(b"250 ok\r\n")
            elif verb == "DATA":
                conn.sendall(b"354 go on\r\n")
                raw = b""
                while (part := lines.readline()) != b".\r\n":
                    raw += part[1:] if part.startswith(b"..") else part
                if self.trick == "REFUSE_DATA":
                    conn.sendall(b"554 not today\r\n")
                    continue
                self.mails.append(message_from_bytes(raw, policy=policy.default))  # type: ignore[arg-type]
                self.receivers.append(to)
                if self.trick == "DROP_AFTER_DATA":
                    return
                conn.sendall(b"250 kept\r\n")
            elif verb == "QUIT":
                conn.sendall(b"221 bye\r\n")
                return
            else:
                conn.sendall(b"250 ok\r\n")
