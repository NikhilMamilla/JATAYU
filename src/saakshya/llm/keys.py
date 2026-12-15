"""Cache key and prompt hash. Pure helpers for deterministic replay.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 1).

key = sha256 of the canonical JSON of (prompt id and version, model_digest, prompt, schema,
options). Any change to the
model weights (digest), the exact prompt text, the output schema or a generation option gives a
new key, so a stale answer can never be replayed for a changed question.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Final

ALGORITHM: Final = "sha256"


def _canonical(data: object) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def prompt_hash(prompt_text: str) -> str:
    """sha256 of the rendered prompt text (recorded on every call)."""
    return hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()


def cache_key(
    model_digest: str,
    prompt: str,
    schema: Mapping[str, object] | None,
    options: Mapping[str, str | int | bool],
    *,
    prompt_id: str = "",
    prompt_version: int = 0,
) -> str:
    """Return the 64-hex cache key for one request. The prompt id and version are part of the key
    (Nikhil, 15 Dec 2026): two prompts that render to the same text never share an answer."""
    payload = {
        "prompt_id": prompt_id,
        "prompt_version": prompt_version,
        "model_digest": model_digest,
        "prompt": prompt,
        "schema": dict(schema) if schema is not None else None,
        "options": dict(options),
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()
