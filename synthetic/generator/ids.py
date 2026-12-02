"""Deterministic identifiers for synthetic fixtures: no wall-clock time, no randomness beyond
the seeded `random.Random` the caller supplies, no network, no real document bytes.

Owner: Nikhil.
"""

from __future__ import annotations

import hashlib

from saakshya.contracts import make_ev_id

_SYNTHETIC_PREFIX = "SYNTHETIC-FIXTURE"


def doc_sha256(scenario_id: str, seed: int, doc_label: str) -> str:
    """A deterministic, synthetic stand-in for a document's content hash. Same
    (scenario_id, seed, doc_label) always yields the same hash; no two distinct synthetic
    documents collide in practice because `doc_label` is unique per document in a case."""
    key = f"{_SYNTHETIC_PREFIX}:{scenario_id}:{seed}:{doc_label}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def account_no_hash(scenario_id: str, seed: int, party_key: str) -> str:
    """A deterministic stand-in for a hashed bank account number. Never a real account number."""
    key = f"{_SYNTHETIC_PREFIX}:ACCOUNT:{scenario_id}:{seed}:{party_key}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def gstin_hash(scenario_id: str, seed: int, party_key: str) -> str:
    """A deterministic stand-in for a hashed GSTIN. Never a real GSTIN."""
    key = f"{_SYNTHETIC_PREFIX}:GSTIN:{scenario_id}:{seed}:{party_key}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def ev_id(sha256: str, kind: str, page: int, row: int) -> str:
    """Thin re-export of the contracts' deterministic evidence-id builder, so generator code
    never constructs the `ev:...` string by hand."""
    return make_ev_id(sha256, kind, page, row)
