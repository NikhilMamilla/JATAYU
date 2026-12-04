"""Shared helpers for scorecard tests (Rishith). All data is synthetic."""

from __future__ import annotations

import copy
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

from saakshya.kernel.scoring import Fact, LoadedScorecard, load_scorecard_from_text
from saakshya.kernel.scoring.safe_yaml import strict_load

SCORECARD_PATH = Path(__file__).resolve().parents[2] / "config" / "scoring" / "scorecard_v1.yaml"


def real_text() -> str:
    return SCORECARD_PATH.read_text(encoding="utf-8")


def real() -> LoadedScorecard:
    return load_scorecard_from_text(real_text())


def real_data() -> dict[str, Any]:
    data = strict_load(real_text())
    assert isinstance(data, dict)
    return copy.deepcopy(data)


def dump(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False)


def strong_facts(**overrides: int | Decimal | None) -> dict[str, Fact]:
    """A clean standard-card applicant; pass NAME=None to remove a fact, NAME=value to change it."""
    values: dict[str, int | Decimal] = {
        "BUREAU_HISTORY_MONTHS": 48,
        "BUREAU_SCORE": 760,
        "BUREAU_DPD30_12M": 0,
        "BUREAU_DPD90_24M": 0,
        "BUREAU_UTILISATION_BP": 2500,
        "BUREAU_ENQUIRIES_6M": 1,
        "VINTAGE_MONTHS": 72,
        "ABB": 84_250_000,
        "BOUNCE_COUNT": 0,
        "CASH_DEPOSIT_SHARE": 1200,
        "DSCR": Decimal("1.62"),
        "BANK_TO_GST_RATIO": Decimal("0.97"),
        "FRAUD_CRITICAL_COUNT": 0,
        "FRAUD_HIGH_COUNT": 0,
        "KYC_MATCH": 1,
    }
    for name, value in overrides.items():
        if value is None:
            values.pop(name, None)
        else:
            values[name] = value
    return {
        name: Fact(value, (f"ev:AAAAAA:F:p001:r{i:03d}",))
        for i, (name, value) in enumerate(values.items())
    }
