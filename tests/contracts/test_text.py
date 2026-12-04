"""Round-trip and invalid-example tests for text.py (CCR-004 item 9)."""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict

from saakshya.contracts.text import UntrustedText

pytestmark = pytest.mark.unit


class _Holder(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    text: UntrustedText


def test_untrusted_text_accepts_normal_string() -> None:
    assert _Holder(text="hello").text == "hello"


def test_untrusted_text_rejects_over_2000_chars() -> None:
    with pytest.raises(ValueError):
        _Holder(text="x" * 2001)


def test_untrusted_text_schema_carries_x_untrusted_marker() -> None:
    schema = _Holder.model_json_schema()
    assert schema["properties"]["text"]["x-untrusted"] is True
