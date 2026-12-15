"""Policy models: the raw YAML shape (strict) and the validated bundle (frozen).

Owner: Saket. Allowed imports: pydantic and the standard library. Status: IMPLEMENTED (Week 1).

These are LOCAL DTOs. They mirror the proposed contract types in CCR-002 (`PolicyRule`,
`PolicyResult`, `PolicyBundle`). When Nikhil freezes contracts, only a thin adapter changes.
Thresholds are `int`, `Decimal`, `str` or a tuple of those. There is no `float` anywhere.
"""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr

SCHEMA_VERSION: Final = "0.1.0"
ThresholdScalar = int | Decimal | str
Threshold = ThresholdScalar | tuple[ThresholdScalar, ...] | None
NO_HASH: Final = "0" * 64


class RuleKind(StrEnum):
    HARD = "HARD"
    SOFT = "SOFT"


class Operator(StrEnum):
    LTE = "LTE"
    GTE = "GTE"
    LT = "LT"
    GT = "GT"
    EQ = "EQ"
    IN = "IN"
    NOT_IN = "NOT_IN"
    BETWEEN = "BETWEEN"
    IS_TRUE = "IS_TRUE"
    IS_FALSE = "IS_FALSE"


class OnUnknown(StrEnum):
    FAIL = "FAIL"
    WARN = "WARN"


class Severity(StrEnum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class PolicyStage(StrEnum):
    """When a rule can be judged. PRE_STRUCTURING rules read case facts. PROPOSAL rules read the
    structured proposal (amount, tenure), which only exists after Structuring ran."""

    PRE_STRUCTURING = "PRE_STRUCTURING"
    PROPOSAL = "PROPOSAL"


class Outcome(StrEnum):
    PASS = "PASS"  # noqa: S105 - an outcome name, not a password
    FAIL = "FAIL"
    UNKNOWN = "UNKNOWN"


class ReasonCode(StrEnum):
    PASS = "PASS"  # noqa: S105 - an outcome name, not a password
    FAIL_THRESHOLD = "FAIL_THRESHOLD"
    UNKNOWN_FACT = "UNKNOWN_FACT"
    UNKNOWN_TYPE = "UNKNOWN_TYPE"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RawRule(_Strict):
    """One rule exactly as written in YAML. `threshold` is checked later against the fact type."""

    id: StrictStr
    version: StrictInt
    kind: RuleKind
    description: StrictStr
    fact: StrictStr
    operator: Operator
    threshold: object = None
    stage: PolicyStage = PolicyStage.PRE_STRUCTURING
    on_unknown: OnUnknown
    severity_on_fail: Severity
    clause_ref: StrictStr
    rationale: StrictStr


class RawStructuring(_Strict):
    min_ticket_paise: StrictInt
    rounding_unit_paise: StrictInt
    max_scenarios: StrictInt
    tenure_options_months: list[StrictInt]


class RawPolicyFile(_Strict):
    synthetic: StrictBool
    policy_id: StrictStr
    version: StrictInt
    rules: list[RawRule]
    pricing: dict[StrictStr, StrictInt]
    structuring: RawStructuring
    sector_map: dict[StrictStr, StrictStr] = Field(default_factory=dict)
    sector_codes_without_nic: list[StrictStr] = Field(default_factory=list)


class PolicyRule(_Strict):
    """A validated rule. `threshold` is already the right Python type for its fact."""

    schema_version: str = SCHEMA_VERSION
    rule_id: str
    version: int
    kind: RuleKind
    description: str
    fact_code: str
    operator: Operator
    threshold: Threshold
    stage: PolicyStage
    on_unknown: OnUnknown
    severity_on_fail: Severity
    clause_ref: str
    rationale: str


class StructuringParams(_Strict):
    min_ticket_paise: int
    rounding_unit_paise: int
    max_scenarios: int
    tenure_options_months: tuple[int, ...]


class PolicyBundle(_Strict):
    """The validated, hashed policy. Rules are sorted by `rule_id`."""

    schema_version: str = SCHEMA_VERSION
    policy_id: str
    version: int
    synthetic: bool
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    rules: tuple[PolicyRule, ...]
    pricing: dict[str, int]
    structuring: StructuringParams
    sector_map: dict[str, str] = Field(default_factory=dict)
    sector_codes_without_nic: tuple[str, ...] = ()


class PolicyResult(_Strict):
    """The verdict on one rule. `input_ev_ids` are the evidence ids behind the fact."""

    schema_version: str = SCHEMA_VERSION
    rule_id: str
    kind: RuleKind
    stage: PolicyStage
    outcome: Outcome
    reason_code: ReasonCode
    observed_value_text: str
    threshold_text: str
    clause_ref: str
    input_ev_ids: tuple[str, ...] = ()
