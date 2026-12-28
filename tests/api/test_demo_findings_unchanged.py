"""The three demo cases give exactly the findings they gave before the carry-forward check (H1).

Real PDF files through the real upload, the real worker and all eight agents, as `spikes/rishith/seed_live_demo.py`
makes them. The expected lists were taken on the base commit `496c24b`, before H1 was written."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.lab import make as lab
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_changed_row_blocks import Desk
from tests.api.test_demo_statements import READ

from saakshya.contracts.enums import DocType
from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store.case_reader import StoreCaseReader

pytestmark = pytest.mark.unit

Row = tuple[str, str, str, str]


def _case(
    desk: Desk,
    name: str,
    build: Callable[[int], Any],
    seed: int,
    without: frozenset[DocType] = frozenset(),
) -> str:
    bundle = demo_bundle(build(seed)[0], name)
    drawn = sample_pdfs(bundle)
    case_id = desk.h.create_case(name)
    statements = iter(bundle.bank_statements)
    for doc in bundle.documents:
        holder = role = None
        if doc.doc_type is DocType.BANK_STATEMENT:
            statement = next(statements)
            holder, role = statement.account_holder_key.title(), statement.holder_role
        if doc.doc_type in READ - without:
            desk.send(
                case_id, lab.File(doc.doc_type.value, "x.pdf", drawn[doc.doc_id], holder, role)
            )
    return case_id


def demo_findings(desk: Desk) -> dict[str, list[Row]]:
    cases = {
        "Palmora Agro": _case(
            desk, "Palmora Agro", build_scenario_a, 2, frozenset({DocType.BANK_STATEMENT})
        ),
        "Talari Traders": _case(desk, "Talari Traders", build_scenario_b, 1),
        "Meruva Textiles": _case(desk, "Meruva Textiles", build_scenario_a, 1),
    }
    for case_id in cases.values():
        desk.h.start_run(case_id)
    port = ingestion_wiring.ingest_port_from_env(desk.h.conn, desk.h.clock, desk.env)
    main.serve(
        desk.h.conn, desk.h.clock, main.prepare(), until_idle=True, worker_id="w", ingest=port
    )
    out: dict[str, list[Row]] = {}
    for name, case_id in cases.items():
        found = StoreCaseReader(desk.h.conn, case_id=case_id, run_no=1).findings()
        out[name] = sorted(
            (f.agent.value, f.code, f.severity.value, str(f.params.get("break_kind", "")))
            for f in found
        )
    return out


EXPECTED: dict[str, list[Row]] = {
    "Meruva Textiles": [
        ("fraud", "MULTIHOP_NOT_ASSESSABLE", "MEDIUM", ""),
        ("fraud", "POSSIBLE_SAME_PARTY", "LOW", ""),
        ("fraud", "POSSIBLE_SAME_PARTY", "LOW", ""),
        ("fraud", "POSSIBLE_SAME_PARTY", "LOW", ""),
    ],
    "Palmora Agro": [("intake", "DOC_MISSING", "HIGH", "")],
    "Talari Traders": [
        ("fraud", "CIRCULAR_TRADING", "CRITICAL", ""),
        ("fraud", "GST_BANK_MISMATCH", "HIGH", ""),
        ("policy", "POLICY_HARD_FAIL", "CRITICAL", ""),
        ("policy", "POLICY_SOFT_FAIL", "HIGH", ""),
        # Changed on purpose (K1): Talari has 3 months of bank statements, so "at most 3 returned
        # cheques in 6 months" (POL-BNC-001, HARD, CRITICAL) can no longer pass on half the
        # history. It could not be checked, and that is one more finding. The two other cases
        # (6 months) are unchanged.
        ("policy", "POLICY_UNKNOWN_FACT", "CRITICAL", ""),
        ("policy", "POLICY_UNKNOWN_FACT", "LOW", ""),
    ],
}


def test_the_three_demo_cases_give_exactly_the_findings_they_gave_before(tmp_path: Path) -> None:
    assert demo_findings(Desk(tmp_path)) == EXPECTED
