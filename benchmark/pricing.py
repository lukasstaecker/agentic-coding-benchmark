from __future__ import annotations

from dataclasses import dataclass

from .models import TokenUsage


@dataclass(frozen=True)
class Pricing:
    input_per_million: float
    cached_input_per_million: float
    cache_write_input_per_million: float
    output_per_million: float


def estimate_cost(usage: TokenUsage, pricing: Pricing) -> float:
    """Estimate API-equivalent cost; reasoning is already included in output."""
    billable_uncached = max(
        0,
        usage.input_tokens
        - usage.cached_input_tokens
        - usage.cache_write_input_tokens,
    )
    cost = (
        billable_uncached * pricing.input_per_million
        + usage.cached_input_tokens * pricing.cached_input_per_million
        + usage.cache_write_input_tokens * pricing.cache_write_input_per_million
        + usage.output_tokens * pricing.output_per_million
    ) / 1_000_000
    return round(cost, 6)
