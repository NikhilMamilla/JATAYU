"""The money circle of a CIRCULAR_TRADING finding, for the screen. Only the finding's own params are read, plus the
set of account-holder keys the store proves are the applicant's. Anything missing or malformed gives None: the screen
then shows the finding's text as before. Nothing here guesses and nothing raises.

`cycle_total_paise` is `CircularCycle.total_paise`: the first hop's amount summed over every trip, so it is the money
that went round the cycle in all trips together, not the amount of one leg.
"""

from __future__ import annotations

import re
from typing import Final

from saakshya.api.schemas import MoneyCirclePartyView, MoneyCircleView
from saakshya.contracts.findings import Finding
from saakshya.kernel.recon.cycles import PARTY_KEYS_SEPARATOR

CODE: Final = "CIRCULAR_TRADING"
LABEL_MAX: Final = 2000  # `UntrustedText`
PAISE_MAX: Final = 10**15  # `Paise`
# The fraud agent's sentence ends "... within {days} days ({repeats} trip(s))." The trips are not a param.
_TRIPS: Final = re.compile(r" \((\d{1,6}) trip\(s\)\)\.$")


def _plain_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def money_circle_view(finding: Finding, applicant_keys: frozenset[str]) -> MoneyCircleView | None:
    if finding.code != CODE:
        return None
    params = finding.params
    keys_text = params.get("cycle_party_keys")
    cycle_len = _plain_int(params.get("cycle_len"))
    total = _plain_int(params.get("cycle_total_paise"))
    elapsed = _plain_int(params.get("elapsed_days"))
    if not isinstance(keys_text, str) or cycle_len is None or total is None or elapsed is None:
        return None
    keys = keys_text.split(PARTY_KEYS_SEPARATOR)
    if len(keys) != cycle_len or cycle_len < 2:
        return None
    if any(not k or len(k) > LABEL_MAX for k in keys):
        return None
    if not 0 <= total <= PAISE_MAX or elapsed < 0:
        return None
    first_applicant = next((i for i, k in enumerate(keys) if k in applicant_keys), 0)
    ordered = keys[first_applicant:] + keys[:first_applicant]
    found = _TRIPS.search(finding.summary)
    trips = int(found.group(1)) if found else None
    others = params.get("other_sets_fit")
    return MoneyCircleView(
        parties=[MoneyCirclePartyView(label=k, is_applicant=k in applicant_keys) for k in ordered],
        amount_paise=total,
        elapsed_days=elapsed,
        trips=trips if trips and trips >= 1 else None,
        other_sets_fit=others if isinstance(others, bool) else None,
    )
