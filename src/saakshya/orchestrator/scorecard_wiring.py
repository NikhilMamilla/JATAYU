"""Loads the one pinned scorecard for the worker (W2-NK-03b).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`load_scorecard` is called by `orchestrator.lifecycle.start_and_run` next to
`policy_wiring.load_active_bundle`, before any store write. A missing, invalid or changed scorecard
file raises, so the worker refuses to start instead of grading against a guess. "Changed" means
its hash differs from `SCORECARD_V1_HASH`, the hash the Credit-Risk agent pins every grade to.
Changing the scorecard (for example version 1.1.0) therefore means changing the file and that
constant in the same PR.

The result carries the validated text and the loaded scorecard. The Credit-Risk owner registers
`make_run_from_text(active.text, pinned_hash=SCORECARD_V1_HASH)` with it in his own PR
(decision D-8: each owner registers their own agent); nothing here registers an agent.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.kernel.scoring import (
    LoadedScorecard,
    ScorecardHashMismatch,
    ScorecardInvalid,
    load_scorecard_from_bytes,
)

SCORECARD_PATH = Path(__file__).resolve().parents[3] / "config" / "scoring" / "scorecard_v1.yaml"


@dataclass(frozen=True)
class ActiveScorecard:
    text: str
    loaded: LoadedScorecard


def load_scorecard(
    path: Path | None = None, pinned_hash: str = SCORECARD_V1_HASH
) -> ActiveScorecard:
    """Read, validate and pin the scorecard. Raises `ScorecardInvalid` (unreadable, invalid) or
    `ScorecardHashMismatch` (valid but not the pinned one). Messages carry no scorecard values."""
    target = path or SCORECARD_PATH
    try:
        data = target.read_bytes()
    except OSError as exc:
        raise ScorecardInvalid([f"scorecard file cannot be read ({type(exc).__name__})"]) from exc
    loaded = load_scorecard_from_bytes(data)
    if loaded.hash != pinned_hash:
        raise ScorecardHashMismatch("the scorecard file does not hash to the pinned scorecard")
    return ActiveScorecard(text=data.decode("utf-8"), loaded=loaded)
