"""The worker process entry point (W2-NK-12). Part 1: the start-up gate.

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`prepare()` runs before the worker claims anything. It loads the one active policy bundle and the
pinned scorecard; if either is invalid, missing or changed it raises `StartupRefused` and the process
must exit without touching the queue or the store. Fail closed: a worker never grades against a guess.
The refusal message is a fixed sentence per code. It carries no policy or scorecard content (the
exception chain is kept for the operator's log, never printed into the message).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Final

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.kernel.policy import PolicyBundle
from saakshya.kernel.policy.errors import PolicyInvalid
from saakshya.kernel.scoring import ScorecardHashMismatch, ScorecardInvalid
from saakshya.orchestrator import policy_wiring, scorecard_wiring

POLICY_INVALID: Final = "POLICY_INVALID"
SCORECARD_INVALID: Final = "SCORECARD_INVALID"
SCORECARD_HASH_MISMATCH: Final = "SCORECARD_HASH_MISMATCH"

_MESSAGES: Final = {
    POLICY_INVALID: "the policy bundle is missing or invalid; the worker did not start",
    SCORECARD_INVALID: "the scorecard is missing or invalid; the worker did not start",
    SCORECARD_HASH_MISMATCH: "the scorecard is not the pinned one; the worker did not start",
}


class StartupRefused(Exception):
    """The worker must not start. `code` is one of the constants above."""

    def __init__(self, code: str) -> None:
        super().__init__(f"{code}: {_MESSAGES[code]}")
        self.code = code


@dataclass(frozen=True)
class Startup:
    bundle: PolicyBundle
    scorecard: scorecard_wiring.ActiveScorecard


def prepare(
    *,
    policy_dir: Path | None = None,
    scorecard_path: Path | None = None,
    pinned_hash: str = SCORECARD_V1_HASH,
) -> Startup:
    """Load and check the policy bundle and the scorecard. Raises `StartupRefused`."""
    try:
        bundle = policy_wiring.load_active_bundle(policy_dir)
    except PolicyInvalid as exc:
        raise StartupRefused(POLICY_INVALID) from exc
    try:
        scorecard = scorecard_wiring.load_scorecard(scorecard_path, pinned_hash)
    except ScorecardHashMismatch as exc:
        raise StartupRefused(SCORECARD_HASH_MISMATCH) from exc
    except ScorecardInvalid as exc:
        raise StartupRefused(SCORECARD_INVALID) from exc
    return Startup(bundle=bundle, scorecard=scorecard)
