"""kernel.policy: lending-policy engine (hard limits enforced in code).

Owner: Saket
Allowed imports: standard library, pydantic, PyYAML (no I/O, no clock, no LLM)
Status: IMPLEMENTED (Week 1): loader, validation, evaluation, hash. Pure functions only.
"""

from saakshya.kernel.policy.engine import blocking, evaluate, required_rule_ids
from saakshya.kernel.policy.errors import PolicyInvalid
from saakshya.kernel.policy.hash import policy_hash
from saakshya.kernel.policy.loader import load_policy_from_bytes, load_policy_from_text
from saakshya.kernel.policy.schema import PolicyBundle, PolicyResult, PolicyRule

__all__ = [
    "PolicyBundle",
    "PolicyInvalid",
    "PolicyResult",
    "PolicyRule",
    "blocking",
    "evaluate",
    "load_policy_from_bytes",
    "load_policy_from_text",
    "policy_hash",
    "required_rule_ids",
]
