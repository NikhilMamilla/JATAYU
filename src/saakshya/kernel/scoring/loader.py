"""Load and validate a scorecard from TEXT (pure: the caller reads the file).

Owner: Rishith. Any problem raises `ScorecardInvalid`; the Credit-Risk worker must then refuse to run (fail closed).
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from saakshya.kernel.scoring.hashing import scorecard_hash
from saakshya.kernel.scoring.safe_yaml import YamlRejected, strict_load
from saakshya.kernel.scoring.schema import Scorecard

MAX_SCORECARD_BYTES = 64 * 1024


class ScorecardInvalid(ValueError):
    """The scorecard text is not acceptable. `problems` lists each issue (location + reason, no values)."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class LoadedScorecard:
    scorecard: Scorecard
    hash: str


def load_scorecard_from_text(text: str) -> LoadedScorecard:
    """Parse, validate and hash. Raises ScorecardInvalid (never returns a partial scorecard)."""
    if len(text.encode("utf-8")) > MAX_SCORECARD_BYTES:
        raise ScorecardInvalid([f"scorecard text is larger than {MAX_SCORECARD_BYTES} bytes"])
    if not text.strip():
        raise ScorecardInvalid(["scorecard text is empty"])
    try:
        data = strict_load(text)
    except YamlRejected as exc:
        raise ScorecardInvalid([str(exc)]) from exc
    if not isinstance(data, dict):
        raise ScorecardInvalid(["the top level must be a mapping"])
    try:
        scorecard = Scorecard.model_validate(data)
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(p) for p in err['loc']) or '(top)'}: {err['msg']}"
            for err in exc.errors()
        ]
        raise ScorecardInvalid(problems) from exc
    return LoadedScorecard(scorecard=scorecard, hash=scorecard_hash(scorecard))


def load_scorecard_from_bytes(data: bytes) -> LoadedScorecard:
    """Same as `load_scorecard_from_text` for raw bytes; non-UTF-8 input is refused."""
    if len(data) > MAX_SCORECARD_BYTES:
        raise ScorecardInvalid([f"scorecard text is larger than {MAX_SCORECARD_BYTES} bytes"])
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScorecardInvalid(["scorecard text is not valid UTF-8"]) from exc
    return load_scorecard_from_text(text)
