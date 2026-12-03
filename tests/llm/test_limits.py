"""T-LLM-40..: the registry decides the tier and the token limit (approved 3 Dec 2026)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saakshya.contracts.llm import ModelTier
from saakshya.llm.fakes import make_request
from saakshya.llm.limits import RegistryLimits, effective_limits

pytestmark = pytest.mark.unit

SMALL, LARGE = ModelTier.SMALL, ModelTier.LARGE


def test_t_llm_40_matching_request_gets_what_it_asked_for() -> None:
    got = effective_limits(RegistryLimits(LARGE, 800), make_request(tier=LARGE, max_tokens=800))
    assert (got.tier, got.max_tokens, got.tier_mismatch) == (LARGE, 800, False)


def test_t_llm_41_request_cannot_raise_max_tokens_above_the_registry() -> None:
    got = effective_limits(RegistryLimits(SMALL, 300), make_request(tier=SMALL, max_tokens=4096))
    assert got.max_tokens == 300


def test_t_llm_42_request_may_lower_max_tokens_below_the_registry() -> None:
    got = effective_limits(RegistryLimits(SMALL, 800), make_request(tier=SMALL, max_tokens=120))
    assert got.max_tokens == 120


def test_t_llm_43_a_request_for_a_bigger_tier_gets_the_registry_tier_and_is_flagged() -> None:
    got = effective_limits(RegistryLimits(SMALL, 800), make_request(tier=LARGE, max_tokens=800))
    assert got.tier is SMALL
    assert got.tier_mismatch is True


def test_t_llm_44_a_request_for_a_smaller_tier_also_gets_the_registry_tier_and_is_flagged() -> None:
    got = effective_limits(RegistryLimits(LARGE, 800), make_request(tier=SMALL, max_tokens=800))
    assert got.tier is LARGE
    assert got.tier_mismatch is True


def test_t_llm_45_registry_limits_must_be_positive() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        RegistryLimits(SMALL, 0)


@given(
    registry_tier=st.sampled_from(ModelTier),
    request_tier=st.sampled_from(ModelTier),
    registry_tokens=st.integers(min_value=1, max_value=4096),
    request_tokens=st.integers(min_value=1, max_value=4096),
)
def test_t_llm_46_never_a_bigger_model_never_more_tokens_than_the_registry(
    registry_tier: ModelTier, request_tier: ModelTier, registry_tokens: int, request_tokens: int
) -> None:
    got = effective_limits(
        RegistryLimits(registry_tier, registry_tokens),
        make_request(tier=request_tier, max_tokens=request_tokens),
    )
    assert got.tier is registry_tier
    assert got.max_tokens <= registry_tokens
    assert got.max_tokens <= request_tokens
    assert got.tier_mismatch == (request_tier is not registry_tier)
