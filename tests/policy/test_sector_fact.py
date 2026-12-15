"""T-POL-100..: `SECTOR_CODE` comes from the Udyam NIC code through the bundle's sector map."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.ids import CaseId, DocId
from saakshya.contracts.parsed import UdyamRecord
from saakshya.kernel.policy import PolicyBundle, blocking, evaluate
from saakshya.kernel.policy.schema import Outcome, PolicyStage

pytestmark = pytest.mark.unit

CASE = CaseId("CASE-0000000001")
DOC = DocId("DOC-000000000001")
NIC_EV = "ev:ABCDEF:F:p001:r001"
MAP = {"10": "MANUFACTURING", "25": "MANUFACTURING", "2520": "ARMS", "92": "GAMBLING"}


class _Reader:
    """Just enough of `CaseReader` for the pre-structuring facts; everything else is empty."""

    def __init__(self, udyam: tuple[UdyamRecord, ...]) -> None:
        self._udyam = udyam

    def udyam_records(self) -> tuple[UdyamRecord, ...]:
        return self._udyam

    def get_risk_assessment(self, case_id: object, run_no: int) -> None:
        return None

    def __getattr__(self, name: str) -> Any:
        return lambda *a, **k: ()


def record(nic: str | None, *, ev: bool = True, doc: str = "DOC-000000000001") -> UdyamRecord:
    return UdyamRecord(
        case_id=CASE,
        doc_id=DocId(doc),
        nic_code=nic,
        field_ev_ids={"nic_code": NIC_EV} if ev and nic is not None else {},
    )


def facts_for(
    *records: UdyamRecord, sector_map: dict[str, str] | None = MAP
) -> tuple[dict[str, Any], dict[str, tuple[str, ...]]]:
    return build_pre_structuring_facts(
        _Reader(tuple(records)),  # type: ignore[arg-type]
        CASE,
        1,
        date(2026, 12, 17),
        sector_map=sector_map,
    )


def test_t_pol_100_a_mapped_code_sets_the_sector_and_its_evidence() -> None:
    facts, ev = facts_for(record("25110"))
    assert facts["SECTOR_CODE"] == "MANUFACTURING"
    assert ev["SECTOR_CODE"] == (NIC_EV,)


def test_t_pol_101_the_longest_prefix_decides() -> None:
    assert facts_for(record("25201"))[0]["SECTOR_CODE"] == "ARMS"


@pytest.mark.parametrize("nic", [None, "", "99999", "abc", "\uff12\uff15\uff11\uff11\uff10"])
def test_t_pol_102_no_code_or_no_hit_sets_no_fact(nic: str | None) -> None:
    facts, ev = facts_for(record(nic))
    assert "SECTOR_CODE" not in facts
    assert "SECTOR_CODE" not in ev


def test_t_pol_103_no_udyam_record_or_an_ambiguous_one_sets_no_fact() -> None:
    assert "SECTOR_CODE" not in facts_for()[0]
    two = facts_for(record("25110"), record("92009", doc="DOC-000000000002"))
    assert "SECTOR_CODE" not in two[0]  # two records: never guess which one counts


def test_t_pol_104_a_code_without_an_evidence_id_sets_no_fact() -> None:
    assert "SECTOR_CODE" not in facts_for(record("25110", ev=False))[0]


def test_t_pol_105_no_map_means_no_fact() -> None:
    assert "SECTOR_CODE" not in facts_for(record("25110"), sector_map=None)[0]
    assert "SECTOR_CODE" not in facts_for(record("25110"), sector_map={})[0]


def _sec(shipped: PolicyBundle, facts: dict[str, Any], ev: dict[str, tuple[str, ...]]) -> Outcome:
    results = evaluate(shipped, facts, ev, PolicyStage.PRE_STRUCTURING)
    return next(r.outcome for r in results if r.rule_id == "POL-SEC-001")


@pytest.mark.parametrize(
    ("nic", "outcome"),
    [
        ("10711", Outcome.PASS),  # food manufacturing
        ("25910", Outcome.PASS),  # fabricated metal, not weapons
        ("25201", Outcome.FAIL),  # weapons and ammunition
        ("92009", Outcome.FAIL),  # gambling and betting
        ("66120", Outcome.FAIL),  # brokerage (stands in for speculative trading)
        ("66190", Outcome.PASS),  # other financial auxiliary: not blocked
        ("84110", Outcome.UNKNOWN),  # public administration: unmapped on purpose
        (None, Outcome.UNKNOWN),
    ],
)
def test_t_pol_106_the_shipped_policy_judges_pos_sec_001_from_the_nic_code(
    shipped: PolicyBundle, nic: str | None, outcome: Outcome
) -> None:
    facts, ev = facts_for(record(nic), sector_map=dict(shipped.sector_map))
    assert _sec(shipped, facts, ev) is outcome


def test_t_pol_107_an_unknown_sector_blocks_and_a_clean_one_does_not_block_on_sec(
    shipped: PolicyBundle,
) -> None:
    facts, ev = facts_for(record("84110"), sector_map=dict(shipped.sector_map))
    results = evaluate(shipped, facts, ev, PolicyStage.PRE_STRUCTURING)
    assert "POL-SEC-001" in {r.rule_id for r in blocking(results)}
    facts, ev = facts_for(record("10711"), sector_map=dict(shipped.sector_map))
    results = evaluate(shipped, facts, ev, PolicyStage.PRE_STRUCTURING)
    assert "POL-SEC-001" not in {r.rule_id for r in blocking(results)}


def test_t_pol_108_every_division_the_product_serves_maps_and_only_92_is_gambling(
    shipped: PolicyBundle,
) -> None:
    """NIC 2008 divisions: 01-03, 05-09, 10-33, 35-39, 41-43, 45-47, 49-53, 55-56, 58-66, 68-75,
    77-82, 85-88, 90-96 are served. 84 (public administration) and 97-99 are left out on purpose."""
    served = [
        *range(1, 4),
        *range(5, 34),
        *range(35, 40),
        *range(41, 44),
        *range(45, 48),
        *range(49, 54),
        55,
        56,
        *range(58, 67),
        68,
        *range(69, 76),
        *range(77, 83),
        *range(85, 89),
        *range(90, 97),
    ]
    two_digit = {k for k in shipped.sector_map if len(k) == 2}
    assert two_digit == {f"{d:02d}" for d in served}
    gambling = {k for k, v in shipped.sector_map.items() if v == "GAMBLING"}
    assert gambling == {"92"}
    assert shipped.sector_map["2520"] == "ARMS"
    assert shipped.sector_map["6612"] == "SPECULATIVE_TRADING"
    assert shipped.sector_codes_without_nic == ("CRYPTO",)
