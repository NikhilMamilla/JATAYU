"""T-STR-20..: `sanctionable` comes from the PROPOSAL-stage HARD rules of the policy bundle, run by
the same kernel engine the Policy agent uses. The limits are never copied into Structuring, so a
test changes the bundle's threshold and the answer follows."""

from __future__ import annotations

import pytest

from saakshya.agents.structuring.sanction import is_sanctionable
from saakshya.contracts.formulas import FormulaResult
from saakshya.kernel.policy.schema import PolicyBundle, PolicyStage
from saakshya.orchestrator import policy_wiring

pytestmark = pytest.mark.unit


def _bundle() -> PolicyBundle:
    return policy_wiring.load_active_bundle()


def _dscr(value: str | None) -> FormulaResult | None:
    if value is None:
        return None
    return FormulaResult(
        formula_id="DSCR_PROFORMA",
        formula_version=1,
        status="OK",
        value_text=value,
        unit="RATIO",
    )


def _inconclusive() -> FormulaResult:
    return FormulaResult(
        formula_id="DSCR_PROFORMA",
        formula_version=1,
        status="INCONCLUSIVE",
        value_text=None,
        unit="RATIO",
        reason="ZERO_DENOMINATOR:debt_service",
    )


def _check(amount: int = 200_000_000, tenure: int = 36, dscr: FormulaResult | None = None) -> bool:
    return is_sanctionable(
        _bundle(),
        amount_paise=amount,
        tenure_months=tenure,
        dscr_proforma=dscr if dscr is not None else _dscr("1.4315"),
    )


def test_t_str_20_a_proposal_inside_every_hard_limit_is_sanctionable() -> None:
    assert _check() is True


def test_t_str_21_above_the_policy_amount_cap_is_not() -> None:
    assert _check(amount=500_000_000) is True  # the cap is "at most"
    assert _check(amount=500_000_001) is False


def test_t_str_22_above_the_policy_tenure_limit_is_not() -> None:
    assert _check(tenure=60) is True
    assert _check(tenure=61) is False


def test_t_str_23_pro_forma_dscr_below_the_minimum_is_not() -> None:
    assert _check(dscr=_dscr("1.25")) is True  # the minimum is "at least"
    assert _check(dscr=_dscr("1.2499")) is False


def test_t_str_24_an_inconclusive_or_missing_pro_forma_dscr_is_not() -> None:
    assert _check(dscr=_inconclusive()) is False
    assert (
        is_sanctionable(_bundle(), amount_paise=200_000_000, tenure_months=36, dscr_proforma=None)
        is False
    )


@pytest.mark.parametrize("amount", [0, -1])
def test_t_str_25_no_amount_is_never_sanctionable(amount: int) -> None:
    assert _check(amount=amount) is False


def test_t_str_26_the_limits_come_from_the_bundle_not_from_this_module() -> None:
    bundle = _bundle()
    rules = tuple(
        r.model_copy(update={"threshold": 100_000_000}) if r.rule_id == "POL-AMT-001" else r
        for r in bundle.rules
    )
    tight = bundle.model_copy(update={"rules": rules})
    kwargs = {"amount_paise": 200_000_000, "tenure_months": 36, "dscr_proforma": _dscr("1.4315")}
    assert is_sanctionable(bundle, **kwargs) is True  # type: ignore[arg-type]
    assert is_sanctionable(tight, **kwargs) is False  # type: ignore[arg-type]


def test_t_str_27_a_bundle_with_no_hard_proposal_rule_is_not_trusted() -> None:
    bundle = _bundle()
    only_pre = tuple(r for r in bundle.rules if r.stage is PolicyStage.PRE_STRUCTURING)
    assert (
        is_sanctionable(
            bundle.model_copy(update={"rules": only_pre}),
            amount_paise=200_000_000,
            tenure_months=36,
            dscr_proforma=_dscr("1.4315"),
        )
        is False
    )


def test_t_str_28_a_looser_bundle_limit_is_followed_too() -> None:
    bundle = _bundle()
    rules = tuple(
        r.model_copy(update={"threshold": 600_000_000}) if r.rule_id == "POL-AMT-001" else r
        for r in bundle.rules
    )
    loose = bundle.model_copy(update={"rules": rules})
    assert (
        is_sanctionable(
            loose, amount_paise=550_000_000, tenure_months=36, dscr_proforma=_dscr("1.4315")
        )
        is True
    )
    assert (
        is_sanctionable(
            bundle, amount_paise=550_000_000, tenure_months=36, dscr_proforma=_dscr("1.4315")
        )
        is False
    )


@pytest.mark.parametrize("text", ["abc", "", "NaN", "Infinity", "1,4"])
def test_t_str_29_a_malformed_pro_forma_dscr_is_missing_not_an_error(text: str) -> None:
    assert _check(dscr=_dscr(text)) is False
