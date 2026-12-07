"""kernel.recon.parties: counterparty canonicalisation and matching (recon_design.md 8.5).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-05), matching rules v2 from spike F3 (spike_verdicts.md F3):
- canonical name: upper case, NFKC; UPI handle domains, ``M/S``, channel words (UPI, NEFT, RTGS,
  IMPS), IFSC codes and digit runs of 4 or more removed; honorifics and legal-form words
  (PVT, PRIVATE, LTD, LIMITED, LLP, CO, COMPANY, THE, AND) dropped; firm-type words such as
  TRADERS and ENTERPRISES **kept** (dropping them merged different firms in F3); short
  abbreviations expanded; SRI/SHRI/SREE/SHREE one token; a simple plural rule; tokens sorted;
- score: the largest of the difflib matching ratio, the token Jaccard index, and (F3 verdict
  item 5) the matching ratio of the de-spaced names in their written order, so ``RAVIKUMAR``
  meets ``RAVI KUMAR``. Integer basis points from integer counts: no float;
- levels: EXACT only for identical non-empty canonical names (a high score alone never
  merges: ARUNA vs KARUNA scores 9629); POSSIBLE at ``recon.party_possible_score_bp`` (8500)
  or more; otherwise DIFFERENT.

Graphs merge only EXACT. POSSIBLE links are reported (``POSSIBLE_SAME_PARTY``, LOW) and a
detection that rests on one is capped at MEDIUM. Names are untrusted document text: a
character outside A-Z and 0-9 (a Cyrillic look-alike, for example) stays inside its token, so
it can never make two different names EXACT.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from enum import StrEnum
from typing import Final

from saakshya.kernel.finance.numeric import BPS_PER_UNIT, FinanceInputError
from saakshya.kernel.finance.rows import Transaction

MATCH_RULES_VERSION: Final = 2
DEFAULT_POSSIBLE_SCORE_BP: Final = 8500
DEFAULT_MAX_NODES_FOR_POSSIBLE: Final = 500
"""Pairwise scoring is quadratic; above this many party nodes POSSIBLE links are not searched
and the result says so (``possible_searched = False``), never silently."""

HONORIFICS: Final = frozenset({"MR", "MRS", "MS", "SMT", "DR", "KUMARI"})
LEGAL_FORM_WORDS: Final = frozenset(
    {"PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "CO", "COMPANY", "THE", "AND"}
)
CHANNEL_WORDS: Final = frozenset({"UPI", "NEFT", "RTGS", "IMPS"})
ABBREVIATIONS: Final = {
    "INDS": "INDUSTRIES",
    "INTL": "INTERNATIONAL",
    "CORPN": "CORPORATION",
    "TRDRS": "TRADERS",
}
SRI_FORMS: Final = frozenset({"SRI", "SHRI", "SREE", "SHREE", "SHRE"})

_UPI_DOMAIN = re.compile(r"@[A-Z0-9.]+")
_MS = re.compile(r"\bM/S\b")
_SEPARATORS = re.compile(r"[\W_]+")
_IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")


class MatchLevel(StrEnum):
    EXACT = "EXACT"
    POSSIBLE = "POSSIBLE"
    DIFFERENT = "DIFFERENT"


def _stem(token: str) -> str:
    if token in SRI_FORMS:
        return "SRI"
    if len(token) > 4 and token.endswith("IES"):
        return token[:-3] + "Y"
    if len(token) > 3 and token.endswith("S") and not token.endswith("SS"):
        return token[:-1]
    return token


def name_tokens(name: str) -> tuple[str, ...]:
    """The matching tokens of a name, in written order (before sorting)."""
    text = unicodedata.normalize("NFKC", name).upper()
    text = _MS.sub(" ", _UPI_DOMAIN.sub(" ", text)).replace("&", " AND ")
    out: list[str] = []
    for raw in _SEPARATORS.split(text):
        if not raw or raw in CHANNEL_WORDS or (raw.isdigit() and len(raw) >= 4):
            continue
        if _IFSC.fullmatch(raw):
            continue
        token = ABBREVIATIONS.get(raw, raw)
        if token in HONORIFICS or token in LEGAL_FORM_WORDS:
            continue
        out.append(_stem(token))
    return tuple(out)


def canonical_party_name(name: str) -> str:
    """Canonical name for matching only (never shown as the party's name)."""
    return " ".join(sorted(name_tokens(name)))


def _ratio_bp(left: str, right: str) -> int:
    matcher = SequenceMatcher(None, left, right, autojunk=False)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    return 2 * matched * BPS_PER_UNIT // (len(left) + len(right))


def score_bp(left: str, right: str) -> int:
    """Similarity of two raw names in basis points (0 when either has no matching token)."""
    lt, rt = name_tokens(left), name_tokens(right)
    if not lt or not rt:
        return 0
    lc, rc = " ".join(sorted(lt)), " ".join(sorted(rt))
    if lc == rc:
        return BPS_PER_UNIT
    jaccard = len(set(lt) & set(rt)) * BPS_PER_UNIT // len(set(lt) | set(rt))
    return max(_ratio_bp(lc, rc), jaccard, _ratio_bp("".join(lt), "".join(rt)))


def _check_score(possible_score_bp: int) -> None:
    if isinstance(possible_score_bp, bool) or not 0 < possible_score_bp <= BPS_PER_UNIT:
        raise FinanceInputError("possible_score_bp must be an integer in 1..10000")


def match_level(
    left: str, right: str, *, possible_score_bp: int = DEFAULT_POSSIBLE_SCORE_BP
) -> MatchLevel:
    _check_score(possible_score_bp)
    lc, rc = canonical_party_name(left), canonical_party_name(right)
    if lc and lc == rc:
        return MatchLevel.EXACT
    if score_bp(left, right) >= possible_score_bp:
        return MatchLevel.POSSIBLE
    return MatchLevel.DIFFERENT


# ------------------------------------------------------------------------------ party nodes


@dataclass(frozen=True, slots=True)
class PartyNode:
    """One counterparty after EXACT merging. ``key`` is the smallest Intake ``party_key`` of the
    node, or ``NAME:`` + canonical name when no row carries a party key."""

    key: str
    canonical_names: tuple[str, ...]
    party_keys: tuple[str, ...]
    ev_ids: tuple[str, ...]
    """The rows attributed to this node, in canonical order."""


@dataclass(frozen=True, slots=True)
class PossibleLink:
    left: str
    right: str
    score_bp: int
    method: str
    left_ev_id: str
    right_ev_id: str
    """One row of each side, so a ``POSSIBLE_SAME_PARTY`` finding cites both."""


@dataclass(frozen=True, slots=True)
class PartyIndex:
    nodes: tuple[PartyNode, ...]
    node_of: dict[str, str]
    """row ev id -> node key, for rows that name a counterparty; other rows are absent."""
    possible: tuple[PossibleLink, ...]
    possible_searched: bool


def _find(parent: dict[str, str], item: str) -> str:
    while parent[item] != item:
        item = parent[item]
    return item


def resolve_parties(
    txns: Iterable[Transaction],
    *,
    possible_score_bp: int = DEFAULT_POSSIBLE_SCORE_BP,
    max_nodes_for_possible: int = DEFAULT_MAX_NODES_FOR_POSSIBLE,
    known_distinct: frozenset[str] = frozenset(),
) -> PartyIndex:
    """Group rows by counterparty. Two rows are the same party (EXACT) when they share an
    Intake ``party_key`` or have identical non-empty canonical names. Rows that name no
    counterparty belong to no node. Input order never changes the result.

    ``known_distinct``: party keys known to be different parties (each account holder with its
    own statement in the case, W2-SW-07). Two nodes that each carry one of them are never a
    POSSIBLE link, however alike their names (``SYN-PARTY-X-B`` and ``SYN-PARTY-X-C``)."""
    _check_score(possible_score_bp)
    rows = sorted(txns, key=lambda t: t.ev_id)
    parent: dict[str, str] = {}
    labels: dict[str, list[str]] = {}
    for txn in rows:
        canonical = canonical_party_name(txn.counterparty_raw or "")
        keys = [f"K:{txn.party_key}"] if txn.party_key else []
        keys += [f"C:{canonical}"] if canonical else []
        if not keys:
            continue
        for key in keys:
            parent.setdefault(key, key)
        for key in keys[1:]:
            parent[_find(parent, key)] = _find(parent, keys[0])
        labels[txn.ev_id] = keys
    members: dict[str, list[str]] = {}
    for ev_id, keys in labels.items():
        members.setdefault(_find(parent, keys[0]), []).append(ev_id)
    by_ev = {t.ev_id: t for t in rows}
    nodes: list[PartyNode] = []
    node_of: dict[str, str] = {}
    for root in sorted(members):
        evs = members[root]
        group = {k for k in parent if _find(parent, k) == root}
        party_keys = tuple(sorted(k[2:] for k in group if k.startswith("K:")))
        canonical_names = tuple(sorted(k[2:] for k in group if k.startswith("C:")))
        key = party_keys[0] if party_keys else "NAME:" + canonical_names[0]
        ordered = tuple(sorted(evs, key=lambda e: (by_ev[e].txn_date, by_ev[e].seq, e)))
        nodes.append(PartyNode(key, canonical_names, party_keys, ordered))
        node_of.update(dict.fromkeys(evs, key))
    nodes.sort(key=lambda n: n.key)
    searched = len(nodes) <= max_nodes_for_possible
    possible = _possible_links(nodes, by_ev, possible_score_bp, known_distinct) if searched else ()
    return PartyIndex(tuple(nodes), node_of, possible, searched)


def _names(node: PartyNode, by_ev: dict[str, Transaction]) -> list[tuple[str, str]]:
    """(raw name, ev id) of the node's named rows, one per distinct canonical name."""
    seen: dict[str, tuple[str, str]] = {}
    for ev_id in node.ev_ids:
        raw = by_ev[ev_id].counterparty_raw
        if raw:
            seen.setdefault(canonical_party_name(raw), (raw, ev_id))
    return [seen[k] for k in sorted(seen)]


def _possible_links(
    nodes: Sequence[PartyNode],
    by_ev: dict[str, Transaction],
    possible_score_bp: int,
    known_distinct: frozenset[str],
) -> tuple[PossibleLink, ...]:
    named = [(node, _names(node, by_ev)) for node in nodes]
    links: list[PossibleLink] = []
    for i, (left, left_names) in enumerate(named):
        for right, right_names in named[i + 1 :]:
            if not known_distinct.isdisjoint(left.party_keys) and not known_distinct.isdisjoint(
                right.party_keys
            ):
                continue  # two known, different account holders
            best: tuple[int, str, str] | None = None
            for left_raw, left_ev in left_names:
                for right_raw, right_ev in right_names:
                    score = score_bp(left_raw, right_raw)
                    if best is None or score > best[0]:
                        best = (score, left_ev, right_ev)
            if best is not None and best[0] >= possible_score_bp:
                links.append(
                    PossibleLink(
                        left.key,
                        right.key,
                        best[0],
                        f"names_v{MATCH_RULES_VERSION}",
                        best[1],
                        best[2],
                    )
                )
    links.sort(key=lambda link: (-link.score_bp, link.left, link.right))
    return tuple(links)
