"""kernel.scoring: deterministic credit scorecard.

Owner: Rishith
Allowed imports: contracts (plus pydantic and pyyaml for the scorecard DTOs and the strict YAML loader)
Status: loader, validation, hash and engine implemented (Week 1); `ScoreResult` is local until contracts v1.0.
Pure: no file I/O (the loader receives text), no clock, no randomness, no other kernel package, no float.
"""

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
    "ScorecardInvalid",
    "load_scorecard_from_bytes",
    "load_scorecard_from_text",
    "score",
]
