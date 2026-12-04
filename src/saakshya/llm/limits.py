"""Which model tier and token limit a call really gets: the prompt registry decides.

Owner: Saket. Allowed imports: standard library and contracts. Status: IMPLEMENTED (the rule only).

Rule approved by Nikhil on 3 Dec 2026 (llm_layer_design.md section 2):
- the request's `max_tokens` is a hint. The client may lower it below the registry value and may
  never raise it above;
- the request's `tier` is a hint. If it differs from the registry tier for that prompt, the
  registry tier is used and the mismatch is reported (`tier_mismatch`). An agent can never pick a
  bigger model.

This module is a pure function over two plain values. It does not load the registry (Week 2) and
does not call anything. The caller (the Week 2 client) logs `tier_mismatch` as a structured log
event with ids only, because `LLMCallRecord` has no field for it.
"""

from __future__ import annotations

from dataclasses import dataclass

from saakshya.contracts.llm import LLMRequest, ModelTier


@dataclass(frozen=True)
class RegistryLimits:
    """What the registry front matter fixes for one prompt id."""

    tier: ModelTier
    max_tokens: int

    def __post_init__(self) -> None:
        if self.max_tokens < 1:
            raise ValueError("registry max_tokens must be at least 1")


@dataclass(frozen=True)
class EffectiveLimits:
    """What the client must use for the call."""

    tier: ModelTier
    max_tokens: int
    tier_mismatch: bool
    """True when the request asked for a different tier than the registry fixes."""


def effective_limits(registry: RegistryLimits, request: LLMRequest) -> EffectiveLimits:
    """The registry tier always; the smaller of the two token limits."""
    return EffectiveLimits(
        tier=registry.tier,
        max_tokens=min(registry.max_tokens, request.max_tokens),
        tier_mismatch=request.tier is not registry.tier,
    )
