"""A stand-in for the online model of the tests: https on 127.0.0.1, it keeps every request it gets, byte for byte.
Its certificate is made when the test starts. Nothing here ever reaches the internet."""

from __future__ import annotations

import contextlib
import json
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from tests.api.mail_server import make_certificate

KEY = "made-up-key-1"
GOOD = "Listen first and let the customer finish. Then say what happens next, and by when."


class ModelServer:
    def __init__(self, folder: Path) -> None:
        self.crt, own = make_certificate(folder)
        self.says: str = GOOD
        self.trick = ""
        self.got: list[tuple[str, dict[str, str], str]] = []
        """(path, headers, body) of every request"""
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers.get("content-length", 0))).decode()
                outer.got.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
                outer.answer(self)

            def log_message(self, *a: object) -> None:
                pass

        self._http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._http.daemon_threads = True
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.crt, own)
        self._http.socket = context.wrap_socket(self._http.socket, server_side=True)
        self.url = f"https://127.0.0.1:{self._http.server_address[1]}/v1"
        threading.Thread(target=self._http.serve_forever, daemon=True).start()

    def answer(self, h: BaseHTTPRequestHandler) -> None:
        if self.trick == "HANG":
            time.sleep(3)
            return
        code = int(self.trick) if self.trick.isdigit() else 200
        reply: Any = {"choices": [{"message": {"role": "assistant", "content": self.says}}]}
        raw = json.dumps(reply).encode()
        if self.trick == "NOT_JSON":
            raw = b"<html>sorry</html>"
        if self.trick == "OTHER_SHAPE":
            raw = b'{"choices": []}'
        if self.trick == "HUGE":
            raw = b"x" * 3_000_000
        h.send_response(code)
        if code == 302:
            h.send_header("location", "https://127.0.0.1:1/elsewhere")
        h.send_header("content-length", str(len(raw)))
        h.end_headers()
        if (
            self.trick == "DRIP"
        ):  # one byte at a time: each one arrives in time, all of them never do
            for b in raw:
                h.wfile.write(bytes([b]))
                h.wfile.flush()
                time.sleep(0.1)
            return
        with contextlib.suppress(OSError):
            h.wfile.write(raw)

    def close(self) -> None:
        self._http.shutdown()
        self._http.server_close()


__all__ = ["GOOD", "KEY", "ModelServer"]
