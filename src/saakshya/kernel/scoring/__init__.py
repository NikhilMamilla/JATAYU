"""kernel.scoring: deterministic credit scorecard.

Owner: Rishith
Allowed imports: contracts (plus pydantic and pyyaml for the scorecard DTOs and the strict YAML loader)
Status: loader, validation, hash and engine implemented (Week 1); `to_risk_assessment` maps the local
`ScoreResult` to contracts 0.2.2 `RiskAssessment` (adapter.py).
Pure: no file I/O (the loader receives text), no clock, no randomness, no other kernel package, no float.
"""

from saakshya.kernel.scoring.adapter import ScorecardHashMismatch, to_risk_assessment
from saakshya.kernel.scoring.engine import Fact, FactorResult, ScoreResult, score
from saakshya.kernel.scoring.loader import (
    LoadedScorecard,
    ScorecardInvalid,
    load_scorecard_from_bytes,
    load_scorecard_from_text,
)

__all__ = [
    "Fact",
    "FactorResult",
    "LoadedScorecard",
    "ScoreResult",
    "ScorecardHashMismatch",
    "ScorecardInvalid",
    "load_scorecard_from_bytes",
    "load_scorecard_from_text",
    "score",
    "to_risk_assessment",
]
