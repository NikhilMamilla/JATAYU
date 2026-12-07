"""kernel.recon.related_party: the related-party detector (recon_design.md 8.3 item 4).

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (W2-SW-08).

Rule: the applicant's transactions with a party that matches someone the KYC packs name as
related: a director, promoter, partner, proprietor, guarantor or group entity.

- **EXACT:** a ``KycPack.related_persons`` entry's ``party_key`` is one of the party node's Intake
  party keys (``parties.resolve_parties``). Its role is the entry's role.
- **POSSIBLE (or EXACT by name):** the ``name`` of a KYC pack whose subject is ``PROMOTER`` or
  ``GUARANTOR``, matched against the node's counterparty names with ``parties.match_level``. Its
  role is the pack's subject. ``RelatedPerson`` carries no name in the contract, so this is the
  only name source; the applicant's own pack (subject ``APPLICANT``) and packs whose subject is
  ``OTHER`` or ``UNKNOWN`` are never used.

A node matching several sources keeps its best level; its roles are listed, sorted, comma-joined.

Severity (8.3 says INFO below 2500 bp and "LOW/MEDIUM above" without a split; the split is set
here and written in the design note): from the larger of the node's inflow share (its credits
over all the applicant's credits) and outflow share (its debits over all debits), INFO below
2500 bp, LOW from 2500 bp, MEDIUM from 5000 bp (exact comparisons). One level higher when the same
party is in a round-trip or cycle finding of the run (``flagged_party_keys``). So a related-party
link alone is never HIGH. A POSSIBLE match is capped at MEDIUM (decision A4).

Evidence: the node's rows, largest amount first, at most 60.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from saakshya.contracts.enums import Severity
from saakshya.contracts.parsed import KycPack
from saakshya.kernel.finance.numeric import BPS_PER_UNIT, Inconclusive, share_bps
from saakshya.kernel.finance.rows import Transaction, canonical_order, is_credit
from saakshya.kernel.recon.parties import (
    DEFAULT_POSSIBLE_SCORE_BP,
    MatchLevel,
    PartyNode,
    match_level,
    resolve_parties,
)

LOW_SHARE_BP: Final = 2500
MEDIUM_SHARE_BP: Final = 5000
NAMED_SUBJECTS: Final = frozenset({"PROMOTER", "GUARANTOR"})
EV_IDS_CAP: Final = 60
_LADDER: Final = (Severity.INFO, Severity.LOW, Severity.MEDIUM, Severity.HIGH)


@dataclass(frozen=True, slots=True)
class RelatedParty:
    party_key: str
    """The party node key (``parties.PartyNode.key``)."""
    role: str
    """The KYC role(s), sorted and comma-joined."""
    match_level: MatchLevel
    inflow_paise: int
    outflow_paise: int
    inflow_share_bp: int
    """Half-even bp of all the applicant's credits; 0 when there is no credit."""
    outflow_share_bp: int
    in_round_trip_or_cycle: bool
    severity: Severity
    ev_ids: tuple[str, ...]


def _share(part: int, whole: int) -> int:
    value = share_bps(part, whole) if whole > 0 else 0
    assert not isinstance(value, Inconclusive)  # part <= whole, both non-negative
    return value


def _severity(
    inflow: int, total_in: int, outflow: int, total_out: int, flagged: bool, level: MatchLevel
) -> Severity:
    def at_least(bp: int) -> bool:
        return inflow * BPS_PER_UNIT >= bp * total_in > 0 or (
            outflow * BPS_PER_UNIT >= bp * total_out > 0
        )

    rank = 2 if at_least(MEDIUM_SHARE_BP) else 1 if at_least(LOW_SHARE_BP) else 0
    rank += 1 if flagged else 0
    if level is MatchLevel.POSSIBLE:
        rank = min(rank, 2)
    return _LADDER[rank]


def _node_match(
    node: PartyNode,
    names: Iterable[str],
    keyed: dict[str, set[str]],
    named: Sequence[tuple[str, str]],
    possible_score_bp: int,
) -> tuple[MatchLevel, set[str]] | None:
    """The node's best match level and the KYC roles matched at that level, or None."""
    matches = [(MatchLevel.EXACT, role) for key in node.party_keys for role in keyed.get(key, ())]
    raw_names = sorted({n for n in names if n})
    for kyc_name, role in named:
        levels = {
            match_level(kyc_name, raw, possible_score_bp=possible_score_bp) for raw in raw_names
        }
        for level in (MatchLevel.EXACT, MatchLevel.POSSIBLE):
            if level in levels:
                matches.append((level, role))
                break
    if not matches:
        return None
    best = (
        MatchLevel.EXACT if any(m is MatchLevel.EXACT for m, _ in matches) else MatchLevel.POSSIBLE
    )
    return best, {role for level, role in matches if level is best}


def find_related_parties(
    txns: Iterable[Transaction],
    kyc_packs: Iterable[KycPack],
    *,
    flagged_party_keys: frozenset[str] = frozenset(),
    possible_score_bp: int = DEFAULT_POSSIBLE_SCORE_BP,
    known_distinct: frozenset[str] = frozenset(),
) -> tuple[RelatedParty, ...]:
    """Related-party links in the applicant's de-duplicated rows, in party key order.
    ``flagged_party_keys``: party node keys (or Intake party keys) of the run's round-trip and
    cycle detections. Input order never changes the result."""
    rows = canonical_order(txns)
    packs = list(kyc_packs)
    keyed: dict[str, set[str]] = {}
    for pack in packs:
        for person in pack.related_persons:
            keyed.setdefault(person.party_key, set()).add(person.role)
    named = sorted({(p.name, p.subject) for p in packs if p.subject in NAMED_SUBJECTS and p.name})
    if not keyed and not named:
        return ()
    parties = resolve_parties(
        rows, possible_score_bp=possible_score_bp, known_distinct=known_distinct
    )
    by_ev = {t.ev_id: t for t in rows}
    total_in = sum(t.amount_paise for t in rows if is_credit(t))
    total_out = sum(t.amount_paise for t in rows if not is_credit(t))
    out: list[RelatedParty] = []
    for node in parties.nodes:
        names = (by_ev[e].counterparty_raw or "" for e in node.ev_ids)
        found = _node_match(node, names, keyed, named, possible_score_bp)
        if found is None:
            continue
        level, roles = found
        legs = [by_ev[e] for e in node.ev_ids]
        inflow = sum(t.amount_paise for t in legs if is_credit(t))
        outflow = sum(t.amount_paise for t in legs if not is_credit(t))
        flagged = node.key in flagged_party_keys or not flagged_party_keys.isdisjoint(
            node.party_keys
        )
        largest_first = sorted(legs, key=lambda t: (-t.amount_paise, t.ev_id))
        out.append(
            RelatedParty(
                party_key=node.key,
                role=",".join(sorted(roles)),
                match_level=level,
                inflow_paise=inflow,
                outflow_paise=outflow,
                inflow_share_bp=_share(inflow, total_in),
                outflow_share_bp=_share(outflow, total_out),
                in_round_trip_or_cycle=flagged,
                severity=_severity(inflow, total_in, outflow, total_out, flagged, level),
                ev_ids=tuple(t.ev_id for t in largest_first)[:EV_IDS_CAP],
            )
        )
    return tuple(out)
