"""What an analyst may not read in full: PAN and bank account numbers. Owner: Rishith.

An analyst looks and decides nothing, so a full PAN or account number is never needed. The server masks them in every
JSON answer it sends to an analyst, keeping the last 4 characters ("SYNCS1234X" -> "XXXXXX234X", "123456789012" ->
"XXXXXXXX9012"), and refuses the page pictures (they are images, so they cannot be masked). Officers and admins are
unchanged. Done in one place, on the way out (`AnalystMaskMiddleware`), so a new route cannot forget it.

What counts:
- a PAN: 5 letters, 4 digits, 1 letter, not inside a longer word; also the PAN inside a GSTIN ("36SYNCS1234X1Z5");
- an account number: a run of 9 to 18 digits inside a text. A value that is only a number ("145010110", "1.4433") is
  a figure, not an account number, and is left alone: no stored field holds a bare account number (the contracts keep
  only a masked form and a hash).
"""

from __future__ import annotations

import json
import re
from typing import Any, Final

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from saakshya.api.errors import API_ERRORS

MASK_ROLE_KEY: Final = "mask_for_analyst"
"""Set to True in the request state by `auth.get_current_user` when the caller is an analyst."""

PAGES_REFUSED: Final = "Your role can read the extracted text, not the page pictures."

_PAN: Final = re.compile(r"(?<![A-Za-z])([A-Za-z]{5}[0-9]{4}[A-Za-z])(?![A-Za-z])")
_ACCOUNT: Final = re.compile(r"(?<![0-9])[0-9]{9,18}(?![0-9])")
_A_NUMBER: Final = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def _keep_last_four(text: str) -> str:
    return "X" * (len(text) - 4) + text[-4:]


def mask_text(text: str) -> str:
    """The same text with every PAN and account number masked. A bare number is a figure and stays."""
    if _A_NUMBER.fullmatch(text):
        return text
    masked = _PAN.sub(lambda m: _keep_last_four(m.group(1)), text)
    return _ACCOUNT.sub(lambda m: _keep_last_four(m.group(0)), masked)


def mask_value(value: Any) -> Any:
    """Every string in a JSON value, masked; keys, numbers and the shape stay as they are."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, list):
        return [mask_value(v) for v in value]
    if isinstance(value, dict):
        return {k: mask_value(v) for k, v in value.items()}
    return value


class AnalystMaskMiddleware:
    """Pure ASGI: for a request whose caller was found to be an analyst, the JSON body of the answer is masked before
    it leaves. Other answers pass untouched and unbuffered. A body that is not valid JSON is not sent at all."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start: Message | None = None
        chunks: list[bytes] = []

        async def masking_send(message: Message) -> None:
            nonlocal start
            if message["type"] == "http.response.start":
                state = scope.get("state") or {}
                content_type = MutableHeaders(scope=message).get("content-type", "")
                if state.get(MASK_ROLE_KEY) and content_type.startswith("application/json"):
                    start = message  # hold it: the length changes
                    return
                await send(message)
                return
            if start is None or message["type"] != "http.response.body":
                await send(message)
                return
            chunks.append(message.get("body", b""))
            if message.get("more_body", False):
                return
            try:
                body = json.dumps(
                    mask_value(json.loads(b"".join(chunks))),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ).encode()
            except (
                ValueError
            ):  # never send an unmasked body: a plain 500 in the usual envelope instead
                spec = API_ERRORS["E-SYS-001"]
                envelope = {
                    "error": {
                        "code": "E-SYS-001",
                        "message": spec.message,
                        "retryable": spec.retryable,
                        "request_id": str((scope.get("state") or {}).get("request_id", "")),
                        "details": {},
                    }
                }
                body = json.dumps(envelope).encode()
                start["status"] = spec.http_status
            headers = MutableHeaders(scope=start)
            headers["content-length"] = str(len(body))
            await send(start)
            await send({"type": "http.response.body", "body": body, "more_body": False})

        await self.app(scope, receive, masking_send)
