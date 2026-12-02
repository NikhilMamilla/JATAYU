"""PolicyRule, PolicyResult, PolicyBundle: the deterministic lending-policy evaluation.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #13). `PolicyRule.rule_id` is NOT validated
against `codes.RULE_CODES`: that registry has no starter list at all (open for Saket's CCR), so
enforcing it now would reject every real rule — unlike `Metric`/`Finding`, whose registries have
starter lists and are enforced (DECISIONS_LOG 2026-12-01). `PolicyRule.params` follows the same
`str -> str | int | bool` convention used elsewhere for typed-but-open params, though the master
does not spell out this field's exact value type.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import RuleKind
from saakshya.contracts.ids import EvidenceId

PolicyParamValue = str | int | bool
PolicyOutcome = Literal["PASS", "FAIL", "UNKNOWN"]


class PolicyRule(BaseModel):
    """One versioned lending-policy rule. Producer: Saket's policy file loader. Consumer: the
    policy engine, `PolicyEnginePort`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    rule_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    kind: RuleKind
    description: str
    params: dict[str, PolicyParamValue] = Field(default_factory=dict)


class PolicyResult(BaseModel):
    """The policy engine's evaluation of one rule for one case. Producer: policy engine
    (`PolicyEnginePort.evaluate`). Consumer: Structuring, the approval invariant. `UNKNOWN` on a
    `HARD` rule is treated as `FAIL` by the policy engine and the approval invariant, not by
    this type itself. `threshold_shown` completes CCR-004 item 4 (decisions E4): `value_shown`
    is kept as-is, and no separate `observed_text` is added."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    rule_id: str = Field(min_length=1)
    outcome: PolicyOutcome
    kind: RuleKind
    input_ev_ids: tuple[EvidenceId, ...] = ()
    value_shown: str
    threshold_shown: str


class PolicyBundle(BaseModel):
    """The versioned, hashed set of rules evaluated together. Producer: Saket's policy file
    loader. Consumer: everything that cites `policy_hash` (e.g. `AgentInput`, `Decision`)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    policy_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    version: int = Field(ge=1)
    rules: tuple[PolicyRule, ...] = ()
