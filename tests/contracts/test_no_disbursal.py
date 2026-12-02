"""S-6: no type, enum value, field name or code anywhere in contracts matches
`/disburs|payout|release_funds/i`. CCR-004 item 4b (decisions B4b)."""

from __future__ import annotations

import json
import re
from enum import Enum

import pytest
from pydantic import BaseModel

import saakshya.contracts as contracts

pytestmark = pytest.mark.unit

_FORBIDDEN = re.compile(r"disburs|payout|release_funds", re.IGNORECASE)


def _offending_strings() -> list[str]:
    offenders: list[str] = []
    for name in contracts.__all__:
        value = getattr(contracts, name)
        if isinstance(value, type) and issubclass(value, BaseModel):
            schema_text = json.dumps(value.model_json_schema())
            if _FORBIDDEN.search(schema_text):
                offenders.append(f"{name} (model schema)")
        elif isinstance(value, type) and issubclass(value, Enum):
            for member in value:
                if _FORBIDDEN.search(str(member.value)):
                    offenders.append(f"{name}.{member.name} = {member.value!r}")
        elif isinstance(value, (frozenset, set, tuple, list)):
            for item in value:
                if isinstance(item, str) and _FORBIDDEN.search(item):
                    offenders.append(f"{name} contains {item!r}")
        elif isinstance(value, dict):
            for key in value:
                if isinstance(key, str) and _FORBIDDEN.search(key):
                    offenders.append(f"{name} key {key!r}")
        if _FORBIDDEN.search(name):
            offenders.append(f"__all__ name {name!r}")
    return offenders


def test_no_disbursal_payout_or_release_funds_anywhere_in_contracts() -> None:
    offenders = _offending_strings()
    assert offenders == [], f"forbidden terms found: {offenders}"
