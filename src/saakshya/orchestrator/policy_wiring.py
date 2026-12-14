"""Loads the one active policy bundle for the worker (W2-NK-03).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`load_active_bundle` is called by `orchestrator.lifecycle.start_and_run` (the one place that starts
a run end to end today) before any store write, and its result is passed to
`worker.run_one_job` / `graph.run_once`. A future long-running worker loop must call it once at
start-up too (none exists yet). An invalid or missing policy file raises `PolicyInvalid`
(an `E-POL-*` code, never retryable): the worker refuses to start rather than evaluate against a
guess. Exactly one `*.yaml` file must exist in `config/policy/`; two would make "the active
bundle" ambiguous, so that also refuses.
"""

from __future__ import annotations

from pathlib import Path

from saakshya.kernel.policy import PolicyBundle, load_policy_from_bytes
from saakshya.kernel.policy.errors import E_POL_INVALID_FILE, PolicyInvalid

POLICY_DIR = Path(__file__).resolve().parents[3] / "config" / "policy"


def load_active_bundle(directory: Path | None = None) -> PolicyBundle:
    directory = directory or POLICY_DIR
    files = sorted(directory.glob("*.yaml"))
    if len(files) != 1:
        raise PolicyInvalid(
            E_POL_INVALID_FILE,
            f"expected exactly one policy file in {directory.name}/, found {len(files)}",
        )
    return load_policy_from_bytes(files[0].read_bytes())
