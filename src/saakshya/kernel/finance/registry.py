"""kernel.finance.registry: the single catalogue of formula ids, versions and implementations.

Owner: Sathwik
Allowed imports: the standard library and ``kernel.finance.*``.
Status: SKELETON (Wed 2 Dec 2026). ``calc`` works for the formulas implemented so far, with a
LOCAL ``FormulaResult`` stand-in. When contracts v0.1 defines ``FormulaPort`` / ``FormulaResult``
(CCR-003 item 9), a thin adapter maps this result onto the contract type; formula ids and
versions stay as they are here.

Failure behaviour: an unknown formula id, a missing input or an unexpected input name is a
programmer error and raises ``FinanceInputError``. Data problems come back as a result with
``status="INCONCLUSIVE"`` and a ``reason``; never 0, never infinity.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from types import MappingProxyType
from typing import Final, Literal

from saakshya.kernel.finance.amortisation import (
    FORMULA_VERSION as AMORT_VERSION,
)
from saakshya.kernel.finance.amortisation import (
    emi_amort,
    max_principal_for_emi,
)
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive

Unit = Literal["PAISE", "RATIO", "BPS"]


@dataclass(frozen=True, slots=True)
class FormulaResult:
    """Local stand-in for the contract ``FormulaResult`` (replaced by an adapter after v0.1)."""

    formula_id: str
    formula_version: int
    status: Literal["OK", "INCONCLUSIVE"]
    value_text: str | None
    unit: Unit
    reason: str | None


@dataclass(frozen=True, slots=True)
class FormulaSpec:
    """One registered formula: id, version, output unit, input names in call order, function."""

    formula_id: str
    version: int
    unit: Unit
    inputs: tuple[str, ...]
    func: Callable[..., int | Decimal | Inconclusive]


FORMULAS: Final[Mapping[str, FormulaSpec]] = MappingProxyType(
    {
        "EMI_AMORT": FormulaSpec(
            "EMI_AMORT",
            AMORT_VERSION,
            "PAISE",
            ("principal_paise", "rate_bps", "tenure_months"),
            emi_amort,
        ),
        "MAX_PRINCIPAL_FOR_EMI": FormulaSpec(
            "MAX_PRINCIPAL_FOR_EMI",
            AMORT_VERSION,
            "PAISE",
            ("emi_capacity_paise", "rate_bps", "tenure_months"),
            max_principal_for_emi,
        ),
    }
)
"""Planned (CCR-003 item 9): DSCR, DSCR_EMI_CAPACITY, SAFE_DIV, BPS_TO_RATIO."""


def calc(formula_id: str, inputs: Mapping[str, int | None]) -> FormulaResult:
    """Evaluate a registered formula by id with named integer inputs."""
    spec = FORMULAS.get(formula_id)
    if spec is None:
        raise FinanceInputError(f"unknown formula id {formula_id!r}")
    expected, given = set(spec.inputs), set(inputs)
    if expected != given:
        raise FinanceInputError(
            f"{formula_id} inputs mismatch: missing {sorted(expected - given)}, "
            f"unexpected {sorted(given - expected)}"
        )
    return _to_result(spec, spec.func(*(inputs[name] for name in spec.inputs)))


def _to_result(spec: FormulaSpec, value: int | Decimal | Inconclusive) -> FormulaResult:
    if isinstance(value, Inconclusive):
        reason = f"{value.reason.value}:{value.detail}" if value.detail else value.reason.value
        return FormulaResult(spec.formula_id, spec.version, "INCONCLUSIVE", None, spec.unit, reason)
    return FormulaResult(spec.formula_id, spec.version, "OK", str(value), spec.unit, None)
