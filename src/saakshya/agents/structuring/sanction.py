"""`sanctionable` for a proposal: the PROPOSAL-stage HARD rules of the policy bundle, judged by the
same kernel engine the Policy agent uses.

Owner: Nikhil (Week 3, Row 4, step 6). Allowed imports: contracts, kernel, ports.
Status: IMPLEMENTED. No limit is written here: the thresholds are read from the bundle by the
engine, so the policy limits stay enforced in one place. The Policy agent still re-evaluates the
stored proposal later, and its stored results win at the approval gate (E-DEC-006).

A proposal is sanctionable when its amount is above zero, the bundle has at least one HARD rule of
the PROPOSAL stage (a bundle with none is not trusted), and no such rule failed or is unknown.
An INCONCLUSIVE, missing or malformed `DSCR_PROFORMA` gives no fact, so POL-DSCR-001 is UNKNOWN and blocks.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from saakshya.contracts.formulas import FormulaResult
from saakshya.kernel.policy import PolicyBundle, evaluate
from saakshya.kernel.policy.engine import blocking
from saakshya.kernel.policy.schema import PolicyStage, RuleKind

AMOUNT_FACT = "PROPOSED_AMOUNT"
TENURE_FACT = "PROPOSED_TENURE_MONTHS"
DSCR_FACT = "DSCR_PROFORMA"


def _dscr_value(result: FormulaResult | None) -> Decimal | None:
    """The DSCR as a number, or None (missing, so POL-DSCR-001 is UNKNOWN) when it is not usable."""
    if result is None or result.status != "OK" or not result.value_text:
        return None
    try:
        value = Decimal(result.value_text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def is_sanctionable(
    bundle: PolicyBundle,
    *,
    amount_paise: int,
    tenure_months: int,
    dscr_proforma: FormulaResult | None,
) -> bool:
    """Never raises. `dscr_proforma` is the helper's result (`DSCR_PROFORMA`), or None."""
    if amount_paise <= 0:
        return False
    facts: dict[str, object] = {AMOUNT_FACT: amount_paise, TENURE_FACT: tenure_months}
    dscr = _dscr_value(dscr_proforma)
    if dscr is not None:
        facts[DSCR_FACT] = dscr
    results = evaluate(bundle, facts, {}, PolicyStage.PROPOSAL)
    if not any(r.kind is RuleKind.HARD for r in results):
        return False
    return not blocking(results)
