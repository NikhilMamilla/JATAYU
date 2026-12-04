"""PolicyRule, PolicyResult, PolicyBundle: the deterministic lending-policy evaluation.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

CCR-002 item 3 (decisions, `docs/contracts/decisions/CCR-002-decisions.md`) replaces the v0.1
master-spec-verbatim shape with a typed rule: `fact_code`, `operator`, `threshold`, `stage`,
`on_unknown`, `severity_on_fail`, `clause_ref`, `rationale`. `params` is kept for backwards
compatibility (existing callers), not for any new use. `rule_id` is NOT validated against
`codes.RULE_CODES`: the policy file is versioned data, and a contract change per policy edit
would defeat the point (CCR-002 item 8); `RULE_CODES` is used only by a test that proves the
shipped v1 policy file's ids are all registered.

`policy_hash` (CCR-002 item 3, decided; clarified CCR-005 item 3, option 1): sha256 of the
canonical JSON of the VALIDATED bundle — sorted keys, `Decimal`s as normalised strings, no
whitespace, `policy_hash` itself excluded — never of the policy file's raw bytes. A comment,
whitespace, key-order or rule-order edit does not change it; any semantic edit does. **The
validated bundle here is `kernel.policy.schema.PolicyBundle`, the internal, pre-adapter shape
the policy loader validates — not a hash of this contract type's own canonical JSON.** The
value is computed once by `kernel.policy.hash` (not in this package: contracts carry no I/O-free
*computation* beyond pure id builders like `make_claim_id`) and carried through unchanged by
`kernel/policy/contract_adapter.py::to_contract_bundle` into this contract type; this module
only documents and validates the field's shape. A caller holding only this contract type and
re-hashing its own canonical JSON would get a different value — there is no code that does
this today.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from saakshya.contracts.enums import RuleKind
from saakshya.contracts.ids import EvidenceId
from saakshya.contracts.money import Paise
from saakshya.contracts.risk import RiskGrade

_PRICED_GRADES = frozenset({RiskGrade.A, RiskGrade.B, RiskGrade.C, RiskGrade.D, RiskGrade.E})
"""`RiskGrade` also has `INCONCLUSIVE`, which is not a grade and is never priced."""

PolicyParamValue = str | int | bool
PolicyOutcome = Literal["PASS", "FAIL", "UNKNOWN"]
PolicyOperator = Literal[
    "LTE", "GTE", "LT", "GT", "EQ", "IN", "NOT_IN", "BETWEEN", "IS_TRUE", "IS_FALSE"
]
PolicyStage = Literal["PRE_STRUCTURING", "PROPOSAL"]
OnUnknown = Literal["FAIL", "WARN"]
PolicyReasonCode = Literal["PASS", "FAIL_THRESHOLD", "UNKNOWN_FACT", "UNKNOWN_TYPE"]
FactValue = int | bool | str | Decimal
"""A policy fact's value at evaluation time. `None` (not part of this union) means UNKNOWN —
carried as `Mapping[str, FactValue | None]` at the `PolicyEnginePort.evaluate` boundary, never
as a sentinel inside this type (CCR-002 item 3; also used for INCONCLUSIVE metrics, A12a)."""
PolicyThreshold = int | str | bool | tuple[int | str | bool, ...] | None
"""Never `float` — a ratio threshold crosses as a `DecimalAsString` (a `str`), per the
project's blanket no-float rule. `None` for `IS_TRUE`/`IS_FALSE` operators, which take none."""

_RULE_ID_PATTERN = r"^[A-Z][A-Z0-9_-]{2,39}$"
_CLAUSE_REF_PATTERN = r"^POL-\d+(\.\d+)*$"


class PolicyRule(BaseModel):
    """One versioned lending-policy rule. Producer: Saket's policy file loader. Consumer: the
    policy engine, `PolicyEnginePort`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    rule_id: str = Field(pattern=_RULE_ID_PATTERN)
    version: int = Field(ge=1, strict=True)
    kind: RuleKind
    description: str = Field(min_length=1)
    fact_code: str = Field(min_length=1)
    operator: PolicyOperator
    threshold: PolicyThreshold = None
    stage: PolicyStage = "PRE_STRUCTURING"
    on_unknown: OnUnknown
    severity_on_fail: str = Field(min_length=1)
    clause_ref: str = Field(pattern=_CLAUSE_REF_PATTERN)
    rationale: str = Field(min_length=1)
    params: dict[str, PolicyParamValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _hard_requires_fail_on_unknown(self) -> Self:
        if self.kind == RuleKind.HARD and self.on_unknown != "FAIL":
            raise ValueError("a HARD rule must have on_unknown=FAIL")
        return self


class PolicyResult(BaseModel):
    """The policy engine's evaluation of one rule for one case. Producer: policy engine
    (`PolicyEnginePort.evaluate`). Consumer: Structuring, the approval invariant. `UNKNOWN` on a
    `HARD` rule is treated as `FAIL` by the policy engine and the approval invariant, not by
    this type itself. `threshold_shown` completes CCR-004 item 4 (decisions E4): `value_shown`
    is kept as-is, and no separate `observed_text` is added. `reason_code`/`clause_ref`/`stage`
    added by CCR-002 item 3."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    rule_id: str = Field(min_length=1)
    outcome: PolicyOutcome
    kind: RuleKind
    input_ev_ids: tuple[EvidenceId, ...] = ()
    value_shown: str
    threshold_shown: str
    reason_code: PolicyReasonCode
    clause_ref: str = Field(pattern=_CLAUSE_REF_PATTERN)
    stage: PolicyStage


class PolicyPricing(BaseModel):
    """Rate by risk grade, A to E, all five required (CCR-002 item 3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rate_bps: dict[RiskGrade, int] = Field(min_length=5, max_length=5)

    @field_validator("rate_bps", mode="before")
    @classmethod
    def _reject_bool_values(cls, value: object) -> object:
        """Runs before pydantic's `int` coercion turns a `bool` into a plain `int`."""
        if isinstance(value, dict):
            for grade, bps in value.items():
                if isinstance(bps, bool):
                    raise ValueError(f"rate_bps[{grade!r}] must be a plain int, not bool")
        return value

    @model_validator(mode="after")
    def _all_five_grades_present_and_in_range(self) -> Self:
        if set(self.rate_bps) != _PRICED_GRADES:
            raise ValueError(
                f"rate_bps must have exactly the five grades {sorted(_PRICED_GRADES)!r}"
            )
        for grade, bps in self.rate_bps.items():
            if not (0 <= bps <= 10000):
                raise ValueError(f"rate_bps[{grade!r}] must be in 0..10000, got {bps}")
        return self

    def rate_bps_for(self, grade: RiskGrade) -> int:
        return self.rate_bps[grade]


class PolicyStructuring(BaseModel):
    """Structuring limits the policy bundle carries (CCR-002 item 3)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_ticket_paise: Paise
    rounding_unit_paise: Paise = Field(gt=0)
    max_scenarios: int = Field(ge=1, le=3, strict=True)
    tenure_options_months: tuple[int, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _tenure_options_are_positive(self) -> Self:
        if any(
            not isinstance(m, int) or isinstance(m, bool) or m <= 0
            for m in self.tenure_options_months
        ):
            raise ValueError("every tenure_options_months entry must be a positive int")
        return self


class PolicyBundle(BaseModel):
    """The versioned, hashed set of rules evaluated together. Producer: Saket's policy file
    loader. Consumer: everything that cites `policy_hash` (e.g. `AgentInput`, `Decision`).
    `policy_id`, `synthetic`, `pricing`, `structuring` added by CCR-002 item 3."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    policy_id: str = Field(min_length=1)
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: int = Field(ge=1, strict=True)
    synthetic: bool
    rules: tuple[PolicyRule, ...] = ()
    pricing: PolicyPricing
    structuring: PolicyStructuring
