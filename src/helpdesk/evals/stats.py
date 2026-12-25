"""Confidence intervals, so every score says how sure we can be with a small sample."""

import math

Z_95 = 1.96  # 95% confidence: how many standard deviations the interval reaches on each side


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for successes/n. Stays inside 0..1, even at 0% or 100%."""
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError(f"need 0 <= successes <= n and n > 0, got {successes}/{n}")
    p = successes / n
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denominator
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denominator
    return max(0.0, center - margin), min(1.0, center + margin)


def percentile(values: list[float], share: float) -> float:
    """The nearest-rank percentile: the smallest value that at least `share` of the values reach.
    Always a value that was really measured, never one invented between two."""
    if not values or not 0 < share <= 1:
        raise ValueError(f"need values and 0 < share <= 1, got {len(values)} values, {share}")
    return sorted(values)[math.ceil(share * len(values)) - 1]
