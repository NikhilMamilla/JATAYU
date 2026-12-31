"""`FindingView.money_circle`: the data the screen draws for a CIRCULAR_TRADING finding.

It is built only from the finding's own params. `cycle_total_paise` is the first hop's amount summed over every trip
(`CircularCycle.total_paise`), so it is the money that went round the cycle in all trips, not one leg. The number of
trips is not a param: it is read from the finding's own sentence, and is null when that sentence does not match.
A missing or malformed param gives null, never an error and never a guess.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from saakshya.api.money_circle import money_circle_view
from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id

pytestmark = pytest.mark.unit

_EV = make_ev_id("c" * 64, "T", 1, 1)
_TEXT = "Money went round 3 parties and back within 40 days ({n} trip(s))."


def _finding(
    *, code: str = "CIRCULAR_TRADING", summary: str | None = None, **changes: object
) -> Finding:
    params: dict[str, int | str] = {
        "cycle_len": 3,
        "cycle_party_keys": "MERUVA TEXTILES>TALARI TRADERS>SONVARA FOODS",
        "cycle_total_paise": 300_000_00,
        "amount_spread_bp": 120,
        "elapsed_days": 40,
        "match_level": "EXACT",
    }
    for key, value in changes.items():
        if value is None:
            params.pop(key, None)
        else:
            params[key] = value  # type: ignore[assignment]
    # model_construct: the contract refuses most malformed params, and these tests need them to reach the reader
    return Finding.model_construct(
        finding_id="FINDING-MC1",
        code=code,
        severity=Severity.CRITICAL,
        basis=FactBasis.RISK_INDICATOR,
        agent=AgentName.FRAUD,
        run_no=1,
        summary=_TEXT.format(n=2) if summary is None else summary,
        params=params,
        ev_ids=(_EV,),
    )


def test_a_cycle_with_no_proved_applicant_has_no_applicant_flag() -> None:
    view = money_circle_view(_finding(), frozenset())
    assert view is not None
    assert [p.label for p in view.parties] == [
        "MERUVA TEXTILES",
        "TALARI TRADERS",
        "SONVARA FOODS",
    ]
    assert [p.is_applicant for p in view.parties] == [False, False, False]
    assert (view.amount_paise, view.elapsed_days, view.trips) == (300_000_00, 40, 2)


def test_the_applicant_comes_first_and_the_cycle_order_is_kept() -> None:
    view = money_circle_view(_finding(), frozenset({"TALARI TRADERS"}))
    assert view is not None
    assert [(p.label, p.is_applicant) for p in view.parties] == [
        ("TALARI TRADERS", True),
        ("SONVARA FOODS", False),
        ("MERUVA TEXTILES", False),
    ]


def test_an_applicant_that_is_not_in_the_cycle_changes_nothing() -> None:
    view = money_circle_view(_finding(), frozenset({"SOMEONE ELSE"}))
    assert view is not None
    assert not any(p.is_applicant for p in view.parties)
    assert view.parties[0].label == "MERUVA TEXTILES"


def test_only_circular_trading_gets_a_money_circle() -> None:
    other = _finding(code="ROUND_TRIPPING")
    assert money_circle_view(other, frozenset()) is None


@pytest.mark.parametrize(
    "param", ["cycle_len", "cycle_party_keys", "cycle_total_paise", "elapsed_days"]
)
def test_a_missing_param_gives_null(param: str) -> None:
    assert money_circle_view(_finding(**{param: None}), frozenset()) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"cycle_len": 4},  # does not match the number of keys
        {"cycle_len": 1, "cycle_party_keys": "ONLY ONE"},
        {"cycle_party_keys": "A>>B>C"},  # an empty label
        {"cycle_party_keys": ">A>B"},
        {"cycle_party_keys": "A>B>" + "X" * 2001},  # longer than a text field may be
        {"cycle_total_paise": -1},
        {"cycle_total_paise": 10**15 + 1},
        {"elapsed_days": -1},
        {"cycle_total_paise": True},
        {"elapsed_days": "40"},
        {"cycle_party_keys": 7},
    ],
)
def test_a_malformed_param_gives_null(changes: dict[str, object]) -> None:
    assert money_circle_view(_finding(**changes), frozenset()) is None


@pytest.mark.parametrize(
    "summary",
    [
        "Money went round 3 parties and back within 40 days.",
        "Money went round 3 parties and back within 40 days (many trip(s)).",
        "Money went round 3 parties and back within 40 days (0 trip(s)).",
        "(2 trip(s)) Money went round.",
        "",
    ],
)
def test_trips_is_null_when_the_sentence_does_not_say_so(summary: str) -> None:
    view = money_circle_view(_finding(summary=summary or " "), frozenset())
    assert view is not None
    assert view.trips is None
    assert view.amount_paise == 300_000_00


def test_one_trip_is_read_from_the_sentence() -> None:
    view = money_circle_view(_finding(summary=_TEXT.format(n=1)), frozenset())
    assert view is not None and view.trips == 1


def test_the_party_labels_are_marked_untrusted_in_the_schema() -> None:
    snapshot = json.loads(
        (Path(__file__).parent / "snapshots" / "openapi.json").read_text(encoding="utf-8")
    )
    schemas = snapshot["components"]["schemas"]
    assert schemas["MoneyCirclePartyView"]["properties"]["label"]["x-untrusted"] is True
    finding = schemas["FindingView"]["properties"]["money_circle"]
    assert {"type": "null"} in finding["anyOf"]


@pytest.mark.parametrize(
    ("params", "said"),
    [
        ({"other_sets_fit": True, "other_sets_count": 3}, True),
        ({"other_sets_fit": True}, True),  # the count was cut short after another set was found
        ({"other_sets_fit": False, "other_sets_count": 0}, False),
        ({}, None),  # cut short before another set was found, or a finding stored before this param
        ({"other_sets_fit": "yes"}, None),
        ({"other_sets_fit": 1}, None),
    ],
)
def test_whether_other_payments_also_fit_is_read_from_the_param(
    params: dict[str, object], said: bool | None
) -> None:
    view = money_circle_view(_finding(**params), frozenset())
    assert view is not None
    assert view.other_sets_fit is said
    assert (view.amount_paise, view.elapsed_days, view.trips) == (300_000_00, 40, 2)
