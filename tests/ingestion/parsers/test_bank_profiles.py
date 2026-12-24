"""T-BNK-50..: layout profiles and the generic fallback (W2-HK-05).

Two bodies of rendered statements: ours (`synthetic/renderers`, contract fixtures, one layout) and the
spike S4 corpus (three layouts, 150-row statements, information rows, overdraft, hard-broken tokens),
imported from the spike script as it was measured. Both are same-author synthetic data; the claim is
"synthetic layouts we render ourselves", never real bank formats."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c

from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement
from saakshya.ingestion.parsers.bank.profile import GENERIC, SYNTHETIC_BANK_ONE

pytestmark = pytest.mark.unit

SPIKE = Path(__file__).resolve().parents[3] / "spikes" / "hansika" / "s4_bank_tables" / "run.py"


def _spike() -> ModuleType:
    spec = importlib.util.spec_from_file_location("s4_bank_tables_spike", SPIKE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses with string annotations look themselves up here
    spec.loader.exec_module(module)
    return module


S4 = _spike()


def statements(scenario: str) -> list[BankStatement]:
    build = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}[scenario]
    bundle, _ = build(1)
    return list(bundle.bank_statements)


A = statements("A")[0]


def same_rows(got, truth) -> int:  # type: ignore[no-untyped-def]
    """Number of rows that differ in a number, a date or a direction (narration whitespace aside)."""
    assert len(got) == len(truth)
    wrong = 0
    for g, t in zip(got, truth, strict=True):
        ok = (g.txn_date, g.direction, g.amount_paise, g.balance_paise) == (
            t.txn_date,
            t.direction,
            t.amount,
            t.balance,
        )
        ok = ok and g.narration.replace(" ", "") == t.narration.replace(" ", "")
        wrong += not ok
    return wrong


# ---- our renderer: named profile, shifted columns -------------------------------------------------


@pytest.mark.parametrize("shift", [0, 9, 25])
@pytest.mark.parametrize(
    "statement", [A, statements("B")[0], statements("C")[0]], ids=["A", "B", "C"]
)
def test_bnk_50_the_named_profile_survives_shifted_columns_with_zero_errors(
    statement: BankStatement, shift: int
) -> None:
    result = parse_bank_statement(render_bank_statement(statement, column_shift=shift).pdf)
    assert result.statement is not None
    got = result.statement
    assert got.profile_id == SYNTHETIC_BANK_ONE.profile_id
    assert got.issues == () and got.balance.clean
    assert [(r.txn_date, r.direction, r.amount_paise, r.balance_paise) for r in got.rows] == [
        (t.txn_date, t.direction, t.amount_paise, t.balance_after_paise)
        for t in statement.transactions
    ]


@pytest.mark.parametrize("variant", [Variant.TAMPERED, Variant.DELETED])
def test_bnk_51_tampered_and_deleted_rows_are_still_detected_when_shifted(variant: Variant) -> None:
    for victim in (0, 7, len(A.transactions) - 1):
        got = parse_bank_statement(
            render_bank_statement(A, variant, row=victim, column_shift=25).pdf
        ).statement
        assert got is not None and not got.balance.clean


# ---- our renderer: the generic fallback ------------------------------------------------------------


def test_bnk_52_the_generic_fallback_reads_a_clean_statement_and_says_so() -> None:
    got = parse_bank_statement(render_bank_statement(A).pdf, GENERIC).statement
    assert got is not None and got.profile_id == "GENERIC" and got.balance.clean
    assert len(got.rows) == len(A.transactions)


@pytest.mark.parametrize("variant", [Variant.TAMPERED, Variant.DELETED])
def test_bnk_53_the_generic_fallback_refuses_a_tampered_or_deleted_statement(
    variant: Variant,
) -> None:
    for victim in range(0, len(A.transactions), 5):
        result = parse_bank_statement(render_bank_statement(A, variant, row=victim).pdf, GENERIC)
        assert result.statement is None
        assert result.failure is not None and result.failure.code == "E-ING-004"


def test_bnk_54_the_generic_fallback_ignores_hidden_text_like_the_profile_does() -> None:
    statement = statements("C")[0]
    pdf = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    got = parse_bank_statement(pdf, GENERIC).statement
    assert got is not None and len(got.rows) == len(statement.transactions)


# ---- the S4 corpus: three layouts, generic fallback --------------------------------------------------


def _base() -> list[object]:
    base = [S4.make_statement(s, 150) for s in range(1, 6)] + [
        S4.make_statement(6, 150, overdraft=True)
    ]
    return base + S4.scenario_statements()


BASE = _base()
LAYOUTS = {"L1": S4.L1, "L2": S4.L2, "L3": S4.L3}


@pytest.fixture(scope="module")
def corpus_results(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, int]]:
    """Parse every base statement in every layout with the generic fallback; count what matters."""
    tmp = tmp_path_factory.mktemp("s4")
    out: dict[str, dict[str, int]] = {}
    for name, layout in LAYOUTS.items():
        tally = {"docs": 0, "accepted": 0, "rows": 0, "wrong": 0, "info": 0}
        for k, statement in enumerate(BASE):
            path = tmp / f"{name}_{k}.pdf"
            S4.render(path, statement, layout)
            tally["docs"] += 1
            result = parse_bank_statement(path.read_bytes(), GENERIC)
            if result.statement is None:
                continue
            truth = S4.truth_rows(statement, layout)
            tally["accepted"] += 1
            tally["rows"] += len(truth)
            tally["wrong"] += same_rows(result.statement.rows, truth)
            tally["info"] += result.statement.info_rows
        out[name] = tally
    return out


@pytest.mark.parametrize("layout", ["L1", "L2", "L3"])
def test_bnk_55_the_generic_fallback_accepts_the_whole_corpus_with_no_wrong_row(
    corpus_results: dict[str, dict[str, int]], layout: str
) -> None:
    tally = corpus_results[layout]
    assert tally["accepted"] == tally["docs"] == len(BASE)
    assert tally["wrong"] == 0
    assert tally["info"] > 0  # the corpus really has information rows, and they were skipped


def test_bnk_56_the_corpus_row_counts_and_why_they_differ_from_the_s4_run(
    corpus_results: dict[str, dict[str, int]],
) -> None:
    rows = {name: t["rows"] for name, t in corpus_results.items()}
    assert rows == {"L1": 949, "L2": 949, "L3": 949}  # 2,847 rows, no wrong row
    # S4 section 4 accepted 901 + 949 + 901 = 2,751 rows. Its generic parser looked at table dates only and
    # refused scenario A and C in the two numeric-date layouts (48 rows each: every day <= 12). This one
    # also reads the printed statement period, whose end date (31/03/2026) settles day-first (design B3),
    # so those four documents are accepted, and read correctly: 2,751 + 96 = 2,847.
    assert sum(rows.values()) - 2751 == 96


@pytest.mark.parametrize("variant", ["tampered", "deleted"])
def test_bnk_57_an_unprofiled_layout_with_one_wrong_amount_or_missing_row_is_never_silent(
    tmp_path: Path, variant: str
) -> None:
    """A short statement is refused; a long one is read with the one place that does not add up named."""
    change = getattr(S4, variant)
    named = total = 0
    for k, statement in enumerate(s for s in BASE if len(s.rows) > 12):
        path = tmp_path / f"{variant}_{k}.pdf"
        S4.render(path, change(statement), S4.L3)
        total += 1
        result = parse_bank_statement(path.read_bytes(), GENERIC)
        if result.statement is None:
            assert result.failure is not None and result.failure.code == "E-ING-004"
        else:
            assert len(result.statement.rows) >= 30 and result.statement.balance.breaks
            named += 1
    assert total > 0 and named > 0


def test_bnk_58_an_unprofiled_layout_with_an_unsettled_date_order_is_refused_as_e_ing_008(
    tmp_path: Path,
) -> None:
    from dataclasses import replace
    from datetime import date

    layout = replace(S4.L3, date_fmt="%d/%m/%Y")
    ambiguous = [S4.make_statement(s, 150, max_day=12) for s in range(11, 14)]  # every day <= 12
    for k, statement in enumerate(ambiguous):
        statement.period = (
            date(2025, 4, 1),
            date(2025, 4, 12),
        )  # and the printed period settles nothing
        path = tmp_path / f"amb_{k}.pdf"
        S4.render(path, statement, layout)
        result = parse_bank_statement(path.read_bytes(), GENERIC)
        assert result.statement is None
        assert result.failure is not None and result.failure.code == "E-ING-008"


def test_bnk_58b_a_printed_period_that_settles_the_order_is_accepted_evidence(
    tmp_path: Path,
) -> None:
    from dataclasses import replace
    from datetime import date

    layout = replace(S4.L3, date_fmt="%d/%m/%Y")
    statement = S4.make_statement(11, 150, max_day=12)  # every table day <= 12 ...
    statement.period = (
        date(2025, 4, 1),
        date(2026, 3, 30),
    )  # ... and the printed period ends on the 30th
    path = tmp_path / "settled.pdf"
    S4.render(path, statement, layout)
    got = parse_bank_statement(path.read_bytes(), GENERIC).statement
    assert got is not None and same_rows(got.rows, S4.truth_rows(statement, layout)) == 0


@pytest.mark.parametrize(
    ("name", "make"),
    [
        ("+9 pt", lambda lay: S4.shifted(lay, 9)),
        ("+25 pt", lambda lay: S4.shifted(lay, 25)),
        ("narrower", lambda lay: S4.narrowed(lay, 60)),
    ],
)
def test_bnk_59_the_spike_l1_layout_survives_the_s4_variants_through_the_named_profile(
    tmp_path: Path, name: str, make: object
) -> None:
    layout = make(S4.L1)  # type: ignore[operator]
    for k, statement in enumerate(BASE[:3] + BASE[6:7]):
        path = tmp_path / f"v_{k}.pdf"
        S4.render(path, statement, layout)
        got = parse_bank_statement(path.read_bytes()).statement
        assert got is not None, name
        assert got.profile_id == SYNTHETIC_BANK_ONE.profile_id
        assert same_rows(got.rows, S4.truth_rows(statement, layout)) == 0
        assert got.balance.clean


def test_bnk_60_a_long_statement_parses_within_the_time_budget(tmp_path: Path) -> None:
    statement = S4.make_statement(99, 3000)
    path = tmp_path / "long.pdf"
    S4.render(path, statement, S4.L1)
    started = time.monotonic()
    got = parse_bank_statement(path.read_bytes()).statement
    elapsed = time.monotonic() - started
    assert got is not None and len(got.rows) == len(S4.truth_rows(statement, S4.L1))
    assert same_rows(got.rows, S4.truth_rows(statement, S4.L1)) == 0
    assert elapsed < 120  # IngestLimits.parse_timeout_s
