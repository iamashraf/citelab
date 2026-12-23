"""The Wilson score interval, the one statistic compare shows beside a rate."""

import math

Z95 = 1.96


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """The 95% interval (as fractions) for k successes in n trials. No trials: the whole range."""
    if not 0 <= k <= n:
        raise ValueError("k must be between 0 and n")
    if n == 0:
        return 0.0, 1.0
    p, z2 = k / n, z * z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    low, high = max(0.0, centre - half), min(1.0, centre + half)
    return (0.0 if k == 0 else low), (1.0 if k == n else high)  # exact ends, no float dust
