from benchmark.models import TokenUsage
from benchmark.pricing import Pricing, estimate_cost


def test_pricing_does_not_double_charge_reasoning() -> None:
    usage = TokenUsage(
        input_tokens=1_000_000,
        cached_input_tokens=200_000,
        cache_write_input_tokens=100_000,
        output_tokens=100_000,
        reasoning_output_tokens=80_000,
    )
    pricing = Pricing(2.5, 0.25, 3.125, 15.0)
    assert estimate_cost(usage, pricing) == 3.6125


def test_cached_tokens_cannot_make_uncached_negative() -> None:
    usage = TokenUsage(input_tokens=10, cached_input_tokens=20)
    pricing = Pricing(2.5, 0.25, 3.125, 15.0)
    assert estimate_cost(usage, pricing) == 0.000005
