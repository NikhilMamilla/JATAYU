"""Policy hash: sha256 of the canonical JSON of the VALIDATED bundle.

Owner: Saket. Allowed imports: standard library and `schema`. Status: IMPLEMENTED (Week 1).

Why the validated bundle and not the file bytes: comments, whitespace, key order and rule order in
the YAML do not change what the policy means, so they must not change the hash. Any change to a
rule, threshold, pricing or structuring value does. The `policy_hash` field is excluded from its
own hash. Decimals are written as normalised strings, so "0.10" and "0.1" give the same hash.
"""

from __future__ import annotations

import hashlib
import json

from saakshya.kernel.policy.schema import PolicyBundle


def policy_hash(bundle: PolicyBundle) -> str:
    """Return the 64-hex sha256 of the bundle's canonical JSON (without its own hash field)."""
    data = bundle.model_dump(mode="json", exclude={"policy_hash"})
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
