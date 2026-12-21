"""T-FIN-41..: the financial-statements parser (W3-SW-01) on scenarios B and B-single.

Since generator 0.6 scenario B, and its single-account variant, carry the same non-bank documents
as A, financial statements included (W2-NK-10). `test_financials_parse.py` and
`test_financials_evidence.py` build A and C only, so nothing parsed B's statements. These tests
close that gap on development seed 1 only; no hold-out seed is built.

Row-3 rule: a number is never repaired. A value that does not come back as printed is a finding,
not something to make pass. All data is synthetic and rendered by the same author as the parser,
so a pass says "works on our synthetic F1 layout", never "works on real accounts".
"""

from __future__ import annotations

import pytest
from synthetic.renderers import financial_statements as fr
from synthetic.renderers.financial_statements import render_financial_statements
from synthetic.scenarios.circular import build_scenario_b

from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import FinancialStatements
from saakshya.ingestion.financials_evidence import FinancialsIdentity, to_financial_statements
from saakshya.ingestion.parsers.financials.parse import (
    OPEX,
    PROFILE_ID,
    parse_financial_statements,
)
from saakshya.ingestion.parsers.financials.report import financials_parse_report

pytestmark = pytest.mark.unit

SEED = 1
CASE_ID = "SYN-CASE-TEST-0001"


def _cases() -> list[tuple[str, FinancialStatements, str, str]]:
    out = []
    for name, related in (("B", True), ("B_single", False)):
        bundle, _label = build_scenario_b(SEED, include_related_statements=related)
        documents = [d for d in bundle.documents if d.doc_type == DocType.FINANCIAL_STATEMENTS]
        assert len(documents) == 1, (name, len(documents))
        (document,) = documents
        out += [(name, fs, document.sha256, document.doc_id) for fs in bundle.financial_statements]
    return out


CASES = _cases()
CASE_IDS = [name for name, *_ in CASES]


def expected_amounts(fs: FinancialStatements) -> dict[str, int]:
    values = {n: getattr(fs, n) for n in fr.CONTRACT_FIELDS if getattr(fs, n) is not None}
    values[OPEX] = fr.operating_expenses(fs)
    return values


def test_fin_41_b_and_b_single_each_carry_exactly_one_statement() -> None:
    """Guards the gap itself: if a generator change drops B's statements, this fails loudly
    instead of the tests below running on nothing."""
    assert sorted(CASE_IDS) == ["B", "B_single"]


@pytest.mark.parametrize(("name", "fs", "sha", "doc_id"), CASES, ids=CASE_IDS)
def test_fin_42_every_value_of_b_and_b_single_equals_the_fixture(
    name: str, fs: FinancialStatements, sha: str, doc_id: str
) -> None:
    result = parse_financial_statements(render_financial_statements(fs).pdf)
    assert result.failure is None, result.failure
    got = result.statements
    assert got is not None
    assert got.profile_id == PROFILE_ID and got.page_count == 1
    assert {k: read.paise for k, read in got.amounts.items()} == expected_amounts(fs)
    assert (got.period_start, got.period_end) == (fs.period.start, fs.period.end)
    assert (got.months_in_period, got.audited) == (fs.months_in_period, fs.audited)
    assert got.breaks == () and got.issues == ()


@pytest.mark.parametrize(("name", "fs", "sha", "doc_id"), CASES, ids=CASE_IDS)
def test_fin_43_b_and_b_single_convert_to_the_fixture_with_contract_evidence(
    name: str, fs: FinancialStatements, sha: str, doc_id: str
) -> None:
    parse = financials_parse_report(render_financial_statements(fs).pdf, max_pages=20)
    assert parse.statements is not None, parse.failure_code
    report = parse.statements
    identity = FinancialsIdentity(case_id=CASE_ID, doc_id=doc_id, doc_sha256=sha, run_no=1)
    conversion = to_financial_statements(report, identity)
    assert conversion.ok and conversion.error_code is None, conversion.error_code
    got = conversion.statements
    assert got is not None
    assert got.model_copy(update={"field_ev_ids": {}}) == fs.model_copy(update={"field_ev_ids": {}})
    fields = [e for e in conversion.evidence if e.kind == "F"]
    assert sorted(got.field_ev_ids.values()) == sorted(e.ev_id for e in fields)
    assert set(got.field_ev_ids) == {p.field for p in report.positions}
    for evidence in fields:
        ev = parse_ev_id(evidence.ev_id)
        assert (ev.kind, ev.page, ev.row) == ("F", evidence.page, evidence.row)
        assert ev.row >= 1 and ev.doc_short == sha[:6].upper()
    assert len({e.ev_id for e in conversion.evidence}) == len(conversion.evidence)
    assert {e.doc_id for e in conversion.evidence} == {doc_id}
