"""Scorecard hash: sha256 of the canonical JSON of the VALIDATED scorecard.

Owner: Rishith. Canonical = keys sorted, no whitespace, ASCII, Decimals as strings, aliases (`from`) as written in YAML.
Consequences (tested): comments, key order and whitespace in the YAML do not change the hash; any threshold does.
The case pins this hash (D14), so a changed scorecard can never silently re-grade an old case.
"""

from __future__ import annotations

import hashlib
import json

from saakshya.kernel.scoring.schema import Scorecard


def canonical_json(scorecard: Scorecard) -> str:
    data = scorecard.model_dump(mode="json", by_alias=True)
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def scorecard_hash(scorecard: Scorecard) -> str:
    return hashlib.sha256(canonical_json(scorecard).encode("ascii")).hexdigest()
