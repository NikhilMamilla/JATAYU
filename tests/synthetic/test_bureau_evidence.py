"""R-RS-03: the four bureau factors the scorecard reads (35 % of the weight) cite their own kind-F
evidence rows, so the Credit-Risk agent does not report them as missing. Development seeds only."""

from __future__ import annotations

import pytest
from tests.synthetic.conftest import ALL_SCENARIOS

from saakshya.contracts.ids import parse_ev_id

pytestmark = pytest.mark.unit

FACTORS = ("dpd30_12m_count", "dpd90_24m_count", "enquiries_6m_count", "utilisation_bp")


@pytest.mark.parametrize("seed", [1, 2, 7, 20])
@pytest.mark.parametrize("name", sorted(ALL_SCENARIOS))
def test_every_bureau_factor_cites_an_evidence_row_that_exists(name: str, seed: int) -> None:
    bundle, _label = ALL_SCENARIOS[name](seed)  # type: ignore[operator]
    stored = {e.ev_id for e in bundle.evidence}
    for report in bundle.bureau_reports:
        for factor in FACTORS:
            ev = report.field_ev_ids[factor]
            assert ev in stored
            assert parse_ev_id(ev).kind == "F"
        ids = [report.field_ev_ids[f] for f in FACTORS]
        assert len(set(ids)) == 4  # one row each, none shared with another field
        assert not set(ids) & {report.field_ev_ids[k] for k in ("bureau_score", "history_months")}
