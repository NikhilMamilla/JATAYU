"""The named DSCR_PROFORMA helper for the Structuring agent.

Owner: Nikhil (Week 3, Row 4, step 5). Allowed imports: contracts, kernel, ports.
Status: IMPLEMENTED. No money maths of its own: the first-year interest and principal come from
`kernel.finance.registry.proforma_dscr_request`, the ratio from `FormulaPort.calc`.

The "existing" side has no profit-and-loss detail here, only two annual figures the Cash-Flow agent
already measured, so they are put into the DSCR request as: CFADS in the profit field, zeros in
depreciation and finance cost, the existing debt service in the principal field. The pro-forma then
adds the proposed loan's first-year interest to finance cost (and takes it off profit, so CFADS is
unchanged) and its first-year principal to principal repayment: only debt service grows.
"""

from __future__ import annotations

from saakshya.contracts.formulas import DscrReq, EmiAmortReq, FormulaResult
from saakshya.contracts.ports import FormulaPort
from saakshya.kernel.finance.registry import FORMULAS, proforma_dscr_request

FORMULA_ID = "DSCR_PROFORMA"


def existing_dscr_request(
    *, cfads_annual_paise: int, existing_debt_service_annual_paise: int
) -> DscrReq:
    """CFADS in the profit field, zeros elsewhere, the existing debt service as principal."""
    return DscrReq(
        profit_after_tax_paise=cfads_annual_paise,
        depreciation_paise=0,
        finance_cost_paise=0,
        principal_repayment_paise=existing_debt_service_annual_paise,
    )


def _inconclusive(reason: str) -> FormulaResult:
    spec = FORMULAS[FORMULA_ID]
    return FormulaResult(
        formula_id=FORMULA_ID,
        formula_version=spec.version,
        status="INCONCLUSIVE",
        value_text=None,
        unit=spec.unit,
        reason=reason,
    )


def proforma_dscr(
    formulas: FormulaPort,
    *,
    cfads_annual_paise: int,
    existing_debt_service_annual_paise: int,
    amount_paise: int,
    rate_bps: int,
    tenure_months: int,
) -> FormulaResult:
    """`DSCR_PROFORMA` of the proposed loan on top of the existing debt service. Never raises: an
    unusable input (no amount, no tenure, a negative figure) gives an INCONCLUSIVE result."""
    if amount_paise <= 0 or tenure_months < 1 or rate_bps < 0:
        return _inconclusive("INVALID_PROPOSAL")
    if existing_debt_service_annual_paise < 0:
        return _inconclusive("NEGATIVE_INPUT:existing_debt_service_annual_paise")
    request = proforma_dscr_request(
        existing_dscr_request(
            cfads_annual_paise=cfads_annual_paise,
            existing_debt_service_annual_paise=existing_debt_service_annual_paise,
        ),
        EmiAmortReq(principal_paise=amount_paise, rate_bps=rate_bps, tenure_months=tenure_months),
    )
    if not isinstance(request, DscrReq):
        reason = request.reason.value
        return _inconclusive(f"{reason}:{request.detail}" if request.detail else reason)
    result = formulas.calc(request)
    return result.model_copy(
        update={"formula_id": FORMULA_ID, "formula_version": FORMULAS[FORMULA_ID].version}
    )
