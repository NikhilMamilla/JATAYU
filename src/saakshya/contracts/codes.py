"""Code registries for metrics, findings, claims, policy rules, and objections, plus the
`validate_code` helper every writer/validator uses instead of accepting free text.

Owner: Nikhil. Owners extend their own registry through a CCR (architecture.md 8).
Allowed imports: pydantic and the standard library only.

Starter lists below are exactly the ones given in NIKHIL_WEEK01_MASTER.md 7.2 #8/#9 (metric and
finding codes). `CLAIM_CODES`, `RULE_CODES`, and most of `OBJECTION_CODES` are intentionally empty:
no starter list for them exists anywhere in the architecture or master prompt, and this module
does not invent one. `validate_code` therefore always returns `False` for those kinds until their
owners submit a CCR — this is fail-closed by design, not a bug.
"""

from __future__ import annotations

from typing import Literal

CodeKind = Literal["metric", "finding", "claim", "rule", "objection"]

METRIC_CODES: frozenset[str] = frozenset(
    {
        "ABB",
        "TOTAL_INFLOW",
        "TOTAL_OUTFLOW",
        "CASH_DEPOSIT_SHARE",
        "EMI_OUTFLOW",
        "BOUNCE_COUNT",
        "DSCR",
        "MONTHLY_TURNOVER",
        "GST_TURNOVER",
        "BANK_TO_GST_RATIO",
    }
)
"""Starter list (master.md 7.2 #8). Sathwik extends through a CCR."""

FINDING_CODES: frozenset[str] = frozenset(
    {
        "CIRCULAR_TRADING",
        "GST_BANK_MISMATCH",
        "WINDOW_DRESSING",
        "ROUND_TRIPPING",
        "RELATED_PARTY",
        "REVERSAL_PATTERN",
        "BALANCE_BREAK",
        "HIDDEN_TEXT",
        "TAMPER_METADATA",
        "UNIT_ANOMALY",
        "MISSING_FILING",
    }
)
"""Starter list (master.md 7.2 #9). Sathwik extends through a CCR."""

CLAIM_CODES: frozenset[str] = frozenset()
"""No starter list specified anywhere; open for CCR (CAM Writer owner: Saket)."""

RULE_CODES: frozenset[str] = frozenset()
"""No starter list specified anywhere; open for CCR (Policy owner: Saket)."""

OBJECTION_CODES: frozenset[str] = frozenset({"AGENT_FAILED"})
"""Only the one "structural" code the master prompt names explicitly (objections.py, master.md
7.2 #10: an Objection without ev_ids is invalid unless its code is in this structural set).
Challenger-asserted objection codes are open for CCR (owner: Saket)."""

_REGISTRIES: dict[CodeKind, frozenset[str]] = {
    "metric": METRIC_CODES,
    "finding": FINDING_CODES,
    "claim": CLAIM_CODES,
    "rule": RULE_CODES,
    "objection": OBJECTION_CODES,
}


def validate_code(kind: CodeKind, code: str) -> bool:
    """Whether `code` is a known code of `kind`. Always `False` for a kind whose registry is
    still empty (see module docstring) — callers must not treat that as "anything goes"."""
    return code in _REGISTRIES[kind]
