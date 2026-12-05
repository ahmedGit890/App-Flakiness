import math


def wilson(passes, n, z=1.96):
    """95% Wilson interval for a proportion. Behaves sensibly for small n and for rates near 0 or 1."""
    if n == 0:
        return (math.nan, math.nan)
    p = passes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def runs_needed(flake_rate, confidence=0.95):
    """Runs needed to see at least one failure with the given confidence, if a test fails
    independently with probability flake_rate on each run."""
    if not 0 < flake_rate < 1:
        raise ValueError("flake_rate must be between 0 and 1 (exclusive)")
    return math.ceil(math.log(1 - confidence) / math.log(1 - flake_rate))


def mean_stdev(values):
    n = len(values)
    if n == 0:
        return (math.nan, math.nan)
    m = sum(values) / n
    if n == 1:
        return (m, 0.0)
    return (m, math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1)))
