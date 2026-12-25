"""The three demo businesses must not share a bank statement, and a real repeat must warn (PDF files through the real
upload, the real worker and the real API)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.lab import make as lab
from synthetic.scenarios import build_scenario_a
from tests.api.test_changed_row_blocks import Desk
from tests.api.test_lifecycle_services import CASES

from saakshya.contracts.enums import DocType

pytestmark = pytest.mark.unit

# the seeds of spikes/rishith/seed_live_demo.py and demo_live_files.py
DEMO = (("Meruva Textiles", 1), ("Palmora Agro", 2), ("Vemora Prints", 3))
READ = {
    DocType.BANK_STATEMENT,
    DocType.FINANCIAL_STATEMENTS,
    DocType.KYC,
    DocType.UDYAM,
    DocType.BUREAU_REPORT,
    DocType.LOAN_APPLICATION,
    DocType.GST_RETURN_3B,
}


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def _case(desk: Desk, name: str, seed: int) -> str:
    bundle = demo_bundle(build_scenario_a(seed)[0], name)
    drawn = sample_pdfs(bundle)
    case_id = desk.h.create_case(name)
    statements = iter(bundle.bank_statements)
    for doc in bundle.documents:
        if doc.doc_type not in READ:
            continue
        holder = role = None
        if doc.doc_type is DocType.BANK_STATEMENT:
            statement = next(statements)
            holder, role = statement.account_holder_key.title(), statement.holder_role
        desk.send(case_id, lab.File(doc.doc_type.value, "x.pdf", drawn[doc.doc_id], holder, role))
    return case_id


def _brief(desk: Desk, case_id: str) -> dict[str, Any]:
    resp = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/brief", headers=desk.h.headers("officer1")
    )
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_the_three_demo_businesses_show_no_warning_and_all_get_grade_a(desk: Desk) -> None:
    ids = {name: _case(desk, name, seed) for name, seed in DEMO}
    for case_id in ids.values():
        desk.run(case_id)
        risk = desk.get(case_id, "/workflow")["risk"]
        assert risk is not None and risk["grade"] == "A", (case_id, risk)
    for name, case_id in ids.items():
        assert _brief(desk, case_id)["reuse"] == [], name


def test_the_same_file_in_a_second_case_shows_the_warning_in_both_cases(desk: Desk) -> None:
    first = _case(desk, "Meruva Textiles", 1)
    second = _case(desk, "Meruva Textiles", 1)
    desk.run(first)
    desk.run(second)
    (seen_in_second,) = _brief(desk, second)["reuse"]
    (seen_in_first,) = _brief(desk, first)["reuse"]
    assert (seen_in_second["other_case_id"], seen_in_second["how"]) == (first, "SAME_FILE")
    assert (seen_in_first["other_case_id"], seen_in_first["how"]) == (second, "SAME_FILE")
    assert CASES  # the same API prefix the other tests use
