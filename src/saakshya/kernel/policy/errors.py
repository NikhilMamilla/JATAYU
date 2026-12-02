"""E-POL error codes and the single exception the policy loader raises.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 1).

An invalid policy file must make the worker refuse to run (fail closed). None of these errors is
retryable: the file has to be fixed by a human. The codes are PROPOSED in CCR-002 item 9 and kept
local here until Nikhil adds them to the contracts error catalogue.
"""

from __future__ import annotations

from typing import Final

E_POL_INVALID_FILE: Final = "E-POL-001"
E_POL_DUPLICATE_ID: Final = "E-POL-002"
E_POL_UNKNOWN_FACT: Final = "E-POL-003"
E_POL_UNSATISFIABLE: Final = "E-POL-004"
E_POL_TYPE_MISMATCH: Final = "E-POL-005"
E_POL_HARD_ON_UNKNOWN: Final = "E-POL-006"
E_POL_LIMIT_EXCEEDED: Final = "E-POL-007"
E_POL_BAD_SECTION: Final = "E-POL-008"

ERROR_RETRYABLE: Final[dict[str, bool]] = {
    E_POL_INVALID_FILE: False,
    E_POL_DUPLICATE_ID: False,
    E_POL_UNKNOWN_FACT: False,
    E_POL_UNSATISFIABLE: False,
    E_POL_TYPE_MISMATCH: False,
    E_POL_HARD_ON_UNKNOWN: False,
    E_POL_LIMIT_EXCEEDED: False,
    E_POL_BAD_SECTION: False,
}


class PolicyInvalid(Exception):
    """The policy file is not acceptable. The worker must refuse to run. Never retryable."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
