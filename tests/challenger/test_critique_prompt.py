"""T-CHL-80: the shipped critique prompt file agrees with the code that calls it. (The prompt
registry that loads it lives in the llm layer; this test reads the file directly so it does not
depend on that module.)"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from saakshya.agents.challenger import critique

pytestmark = pytest.mark.unit

PROMPT = (
    Path(__file__).resolve().parents[2]
    / "src/saakshya/llm/prompts"
    / f"{critique.PROMPT_ID}.v{critique.PROMPT_VERSION}.md"
)


def _split() -> tuple[dict[str, object], str]:
    _, front, body = PROMPT.read_text(encoding="utf-8").split("---\n", 2)
    return yaml.safe_load(front), body


def test_t_chl_80_the_front_matter_matches_the_constants() -> None:
    meta, _ = _split()
    assert meta["id"] == critique.PROMPT_ID and meta["version"] == critique.PROMPT_VERSION
    assert meta["tier"] == "LARGE" and meta["schema_name"] == critique.SCHEMA_NAME
    assert meta["variables"] == ["claims_block"] and meta["max_tokens"] == critique.MAX_TOKENS


def test_t_chl_81_the_body_uses_only_the_declared_variable_once_and_forbids_the_same_words() -> (
    None
):
    _, body = _split()
    assert re.findall(r"\{(\w+)\}", body) == ["claims_block"]
    assert body.count("{claims_block}") == 1
    assert "SYSTEM:" in body and "USER:" in body and body.isascii()
    for word in ("digit", "approve", "sanction", "reject", "decline", "advisory"):
        assert word in body


def test_t_chl_82_the_prompt_names_the_one_advisory_code() -> None:
    _, body = _split()
    assert critique.ADVISORY_CODE in body
