"""Loads the one active policy bundle for the worker (W2-NK-03).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

`load_active_bundle` is called once at worker start and its result is passed to
`worker.run_one_job` / `graph.run_once`. An invalid or missing policy file raises `PolicyInvalid`
(an `E-POL-*` code, never retryable): the worker refuses to start rather than evaluate against a
guess. Exactly one `*.yaml` file must exist in `config/policy/`; two would make "the active
bundle" ambiguous, so that also refuses.
"""

from __future__ import annotations

from pathlib import Path

from saakshya.kernel.policy import PolicyBundle, load_policy_from_bytes
from saakshya.kernel.policy.errors import E_POL_INVALID_FILE, PolicyInvalid

POLICY_DIR = Path(__file__).resolve().parents[3] / "config" / "policy"


def load_active_bundle(directory: Path = POLICY_DIR) -> PolicyBundle:
    files = sorted(directory.glob("*.yaml"))
    if len(files) != 1:
        raise PolicyInvalid(
            E_POL_INVALID_FILE,
            f"expected exactly one policy file in {directory.name}/, found {len(files)}",
        )
    return load_policy_from_bytes(files[0].read_bytes())
