"""Related-party detector (recon_design.md 8.3 item 4): T-REC-30..33 from the design note,
T-RP-01..03 for the KYC sources, the share boundaries and evidence (W2-SW-08), P-RP-01.

Every fixture is hand-built and synthetic: no generated scenario has a KYC related person (A and C
have only the applicant's pack; B has no KYC pack).
"""

from __future__ import annotations

from datetime import date, timedelta
from fractions import Fraction
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.parsed import KycPack, RelatedPerson
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.recon.parties import MatchLevel
from saakshya.kernel.recon.related_party import RelatedParty, find_related_parties

pytestmark = pytest.mark.unit
D0 = date(2026, 4, 1)
LAKH = 1_00_000 * 100
KYC_EV = "ev:BBBBBB:F:p001:r001"


def txn(
    k: int, direction: str, paise: int, name: str | None = None, key: str | None = None
) -> Transaction:
    return Transaction.model_validate(
        {
            "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
            "statement_id": "STMT-AAAAAA-01",
            "account_holder_key": "HOLDER-1",
            "account_no_hash": "a" * 64,
            "seq": k,
            "txn_date": D0 + timedelta(days=k),
            "direction": direction,
            "amount_paise": paise,
            "narration": f"NEFT {direction} {name or ''}".strip(),
            "counterparty_raw": name,
            "party_key": key,
        }
    )


def person(key: str, role: str = "DIRECTOR") -> KycPack:
    return KycPack(
        subject="APPLICANT",
        name="SHAKTI TEXTILES PVT LTD",
        related_persons=(RelatedPerson(party_key=key, role=role, ev_id=KYC_EV),),  # type: ignore[arg-type]
    )


def named(name: str, subject: str = "PROMOTER") -> KycPack:
    return KycPack(subject=subject, name=name)  # type: ignore[arg-type]


def business(k0: int, paise: int) -> list[Transaction]:
    """Unrelated credits and debits that set the denominators."""
    return [txn(k0, "CR", paise, "MEHTA STEEL WORKS"), txn(k0 + 1, "DR", paise, "ACME SUPPLY CO")]


def as_finding(found: RelatedParty) -> Finding:
    """The contract finding the Fraud agent writes: evidence kind T, POSSIBLE capped at MEDIUM."""
    return Finding(
        finding_id="FND-TEST-0001",
        code="RELATED_PARTY",
        severity=found.severity,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary="related party",
        params={
            "party_key": found.party_key,
            "role": found.role,
            "inflow_share_bp": found.inflow_share_bp,
            "outflow_share_bp": found.outflow_share_bp,
            "match_level": found.match_level.value,
        },
        ev_ids=found.ev_ids,
    )


def test_t_rec_30_exact_link_with_small_shares_is_info() -> None:
    rows = [txn(1, "CR", LAKH, "R K SHARMA", "SYN-DIR-1"), *business(2, 9 * LAKH)]
    (found,) = find_related_parties(rows, [person("SYN-DIR-1")])
    assert (found.party_key, found.role, found.match_level) == (
        "SYN-DIR-1",
        "DIRECTOR",
        MatchLevel.EXACT,
    )
    assert (found.inflow_paise, found.inflow_share_bp, found.outflow_share_bp) == (LAKH, 1000, 0)
    assert (found.severity, found.ev_ids) == (Severity.INFO, (rows[0].ev_id,))
    assert as_finding(found).severity is Severity.INFO


def test_t_rec_31_share_bands_are_exact_and_either_side_counts() -> None:
    def severity(related: int, other: int, direction: str = "CR") -> Severity:
        rows = [txn(1, direction, related, None, "SYN-DIR-1")]
        rows += [txn(2, direction, other, "MEHTA STEEL WORKS")]
        (found,) = find_related_parties(rows, [person("SYN-DIR-1")])
        return found.severity

    assert severity(2499, 7501) is Severity.INFO
    assert severity(2500, 7500) is Severity.LOW  # exactly 2500 bp
    assert severity(4999, 5001) is Severity.LOW
    assert severity(5000, 5000) is Severity.MEDIUM  # exactly 5000 bp
    assert severity(2500, 7500, "DR") is Severity.LOW  # outflow share counts the same
    assert severity(9000, 1000, "DR") is Severity.MEDIUM


def test_t_rec_32_one_level_higher_with_a_round_trip_or_cycle() -> None:
    rows = [txn(1, "CR", 6 * LAKH, None, "SYN-DIR-1"), *business(2, 4 * LAKH)]
    (plain,) = find_related_parties(rows, [person("SYN-DIR-1")])
    (flagged,) = find_related_parties(
        rows, [person("SYN-DIR-1")], flagged_party_keys=frozenset({"SYN-DIR-1"})
    )
    assert (plain.severity, plain.in_round_trip_or_cycle) == (Severity.MEDIUM, False)
    assert (flagged.severity, flagged.in_round_trip_or_cycle) == (Severity.HIGH, True)
    small = [txn(1, "CR", LAKH, "R K SHARMA"), *business(2, 9 * LAKH)]
    by_name = frozenset({"NAME:K R SHARMA"})  # a node with no Intake key: its NAME: key
    (info_up,) = find_related_parties(small, [named("R K SHARMA")], flagged_party_keys=by_name)
    assert info_up.severity is Severity.LOW


def test_t_rec_33_possible_name_match_only_is_capped_at_medium() -> None:
    rows = [txn(1, "CR", 6 * LAKH, "RAVI KUMAR SHARMA"), *business(2, 4 * LAKH)]
    (found,) = find_related_parties(
        rows,
        [named("RAVIKUMAR SHARMA", "GUARANTOR")],
        flagged_party_keys=frozenset({"NAME:KUMAR RAVI SHARMA"}),
    )
    assert (found.match_level, found.role) == (MatchLevel.POSSIBLE, "GUARANTOR")
    assert found.severity is Severity.MEDIUM  # MEDIUM + 1 for the round-trip, capped
    assert as_finding(found).severity is Severity.MEDIUM
    assert find_related_parties(rows, [named("PRIYA ENTERPRISES")]) == ()  # DIFFERENT


def test_t_rp_01_kyc_sources() -> None:
    rows = [
        txn(1, "CR", LAKH, "SHAKTI TEXTILES PVT LTD"),
        txn(2, "DR", LAKH, "R K SHARMA", "SYN-DIR-1"),
        *business(3, 8 * LAKH),
    ]
    assert find_related_parties(rows, []) == ()
    # the applicant's own pack name, and OTHER / UNKNOWN subjects, are never matched by name
    own = KycPack(subject="APPLICANT", name="SHAKTI TEXTILES PVT LTD")
    other = [named("SHAKTI TEXTILES", "OTHER"), named("SHAKTI TEXTILES", "UNKNOWN"), own]
    assert find_related_parties(rows, other) == ()
    # one node, two sources: an EXACT key match and an EXACT name match, roles joined
    both = [person("SYN-DIR-1", "DIRECTOR"), named("SHARMA R K", "GUARANTOR")]
    (found,) = find_related_parties(rows, both)
    assert (found.party_key, found.role) == ("SYN-DIR-1", "DIRECTOR,GUARANTOR")
    # an EXACT match drops the roles that only POSSIBLE-match the same node
    mixed = [person("SYN-DIR-1", "DIRECTOR"), named("SHARMAA R K", "PROMOTER")]
    (exact,) = find_related_parties(rows, mixed)
    assert (exact.match_level, exact.role) == (MatchLevel.EXACT, "DIRECTOR")
    # a related person with no transaction makes no finding
    assert find_related_parties(rows, [person("SYN-DIR-9")]) == ()


def test_t_rp_02_shares_are_zero_without_a_denominator() -> None:
    rows = [txn(1, "CR", LAKH, None, "SYN-DIR-1")]
    (found,) = find_related_parties(rows, [person("SYN-DIR-1")])
    assert (found.inflow_share_bp, found.outflow_share_bp) == (10_000, 0)
    assert found.severity is Severity.MEDIUM


def test_t_rp_03_evidence_is_the_nodes_rows_largest_first_capped() -> None:
    rows = [txn(k, "CR" if k % 2 else "DR", k * 1000, None, "SYN-DIR-1") for k in range(1, 71)]
    (found,) = find_related_parties(rows, [person("SYN-DIR-1")])
    assert len(found.ev_ids) == 60
    assert found.ev_ids[:2] == (rows[69].ev_id, rows[68].ev_id)
    assert as_finding(found).ev_ids == found.ev_ids


@settings(max_examples=40, deadline=None)
@given(
    st.lists(
        st.tuples(
            st.sampled_from(["CR", "DR"]),
            st.integers(min_value=1, max_value=10**8),
            st.sampled_from([("R K SHARMA", None), (None, "SYN-DIR-1"), ("MEHTA STEEL", None)]),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_p_rp_01_order_free_and_shares_by_hand(rows_in: list[tuple[str, int, Any]]) -> None:
    rows = [txn(k + 1, d, p, n, key) for k, (d, p, (n, key)) in enumerate(rows_in)]
    packs = [person("SYN-DIR-1"), named("SHARMA R K")]
    found = find_related_parties(rows, packs)
    assert find_related_parties(list(reversed(rows)), list(reversed(packs))) == found
    total_in = sum(p for d, p, _ in rows_in if d == "CR")
    for f in found:
        assert f.severity is not Severity.HIGH  # never HIGH without a round-trip or cycle
        if total_in:  # half-even, worked by hand
            assert f.inflow_share_bp == round(Fraction(f.inflow_paise * 10_000, total_in))
