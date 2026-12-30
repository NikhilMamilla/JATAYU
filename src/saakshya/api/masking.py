"""What an analyst may not read in full: PAN and bank account numbers. Owner: Rishith.

An analyst looks and decides nothing, so a full PAN or account number is never needed. The server masks them in every
JSON answer it sends to an analyst, keeping the last 4 characters ("SYNCS1234X" -> "XXXXXX234X", "123456789012" ->
"XXXXXXXX9012"), and refuses the page pictures (they are images, so they cannot be masked). Officers and admins are
unchanged. Done in one place, on the way out (`AnalystMaskMiddleware`), so a new route cannot forget it.

What counts:
- a PAN: 5 letters, 4 digits, 1 letter, not inside a longer word; also the PAN inside a GSTIN ("36SYNCS1234X1Z5");
- an account number: a run of 9 to 18 digits inside a text, or the same written in groups of four ("1234 5678 9012"). A value that is only a number ("145010110", "1.4433") is
  a figure, not an account number, and is left alone: no stored field holds a bare account number (the contracts keep
  only a masked form and a hash). A row of years ("2023 2024 2025") stays; four digits more after it, and it is masked.

What is never masked, because it is ours and cannot be a PAN or an account number, and masking it would break it:
- a policy limit, only in its own two fields and only as an operator and one number ("LTE 500000000", in paise);
- a field whose name ends in `_id`, `_ids`, `_hash` or `sha256` (case_id, ev_ids, proposal_hash, doc_sha256);
- inside any text: a hash or token of 32+ hex characters, a UUID, and an id we make (CASE-, RUN-, DEC-, MSG-, USER-,
  LEDGER-, UPL-, CLAIM-, OBJ-, DOC- followed by letters, digits and dashes). About a third of SHA-256 values and a few
  in a hundred CASE- ids hold a run of 9+ digits, which the account rule would otherwise cut.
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
_YEAR: Final = r"(?:19|20)[0-9]{2}"
_ACCOUNT: Final = re.compile(
    r"(?<![0-9])(?:[0-9]{9,18}"
    # only years: three, and no fourth group or one more year ("2023 2024 2025"); fixed length, so long texts stay fast
    rf"|(?!{_YEAR}(?:[ -]{_YEAR}){{2}}(?:[ -]{_YEAR}(?![0-9])|(?![0-9]|[ -][0-9]{{4}}(?![0-9]))))"
    rf"(?!(?<=[0-9]{{2}}[-/.][0-9]{{2}}[-/.]){_YEAR})"  # the year at the end of a date
    r"[0-9]{4}(?:[ -][0-9]{4}){2,3}(?:[ -][0-9]{1,2})?)(?![0-9])"
)
_A_NUMBER: Final = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_A_LIMIT: Final = re.compile(r"(?:GTE|LTE|GT|LT|EQ) [0-9]+(?:\.[0-9]+)?")
_LIMIT_FIELDS: Final = ("threshold_text", "needed")
"""Written by the policy engine from our own config, never from a paper."""
_OURS: Final = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"  # a UUID
    r"|[0-9a-fA-F]{32,}"  # a hash or a random token
    r"|(?:CASE|RUN|DEC|MSG|USER|LEDGER|UPL|CLAIM|OBJ|DOC)-[A-Za-z0-9-]+"  # an id we make
    r")(?![A-Za-z0-9])"
)
_KEPT_FIELDS: Final = ("_id", "_ids", "_hash", "sha256")


def _keep_last_four(text: str) -> str:
    return "X" * (len(text) - 4) + text[-4:]


def _mask_free_text(text: str) -> str:
    masked = _PAN.sub(lambda m: _keep_last_four(m.group(1)), text)
    return _ACCOUNT.sub(lambda m: _keep_last_four(m.group(0)), masked)


def mask_text(text: str) -> str:
    """The same text with every PAN and account number masked. A bare number is a figure and stays; our own ids,
    hashes and UUIDs stay whole, and only the text between them is masked."""
    if _A_NUMBER.fullmatch(text):
        return text
    parts: list[str] = []
    end = 0
    for kept in _OURS.finditer(text):
        parts += [_mask_free_text(text[end : kept.start()]), kept.group(0)]
        end = kept.end()
    parts.append(_mask_free_text(text[end:]))
    return "".join(parts)


def mask_value(value: Any, field: str = "") -> Any:
    """Every string in a JSON value, masked; keys, numbers and the shape stay as they are, and so does every value of
    an id or hash field (`field` is the name of the field the value sits in)."""
    if field.endswith(_KEPT_FIELDS):
        return value
    if isinstance(value, str):
        if field in _LIMIT_FIELDS and _A_LIMIT.fullmatch(value):
            return value
        return mask_text(value)
    if isinstance(value, list):
        return [mask_value(v, field) for v in value]
    if isinstance(value, dict):
        return {k: mask_value(v, k) for k, v in value.items()}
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
