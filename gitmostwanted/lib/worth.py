import math
from statistics import mean


def worth_step(curr: float, previous: list) -> int:
    """
    The worth change for a new monthly activity mean (#239), relative to the repository's own
    recent history: worth is earned slowly by holding steady and lost in proportion to a decline.
    """
    if curr < 1:  # no activity at all
        return -3
    baseline = mean(previous[-3:]) if previous else 0
    if baseline <= 0 or curr / baseline >= 0.9:
        return 1
    # -10..29% -> -1, -30..50% -> -2, about -65% -> -3, -75% and more -> -4
    return max(-4, math.floor(2 * math.log2(curr / baseline)))


def worth_from_history(values: list, start: int, maximum: int) -> int:
    """The worth a repository ends up with after its monthly means, oldest first."""
    worth = start
    for i, value in enumerate(values):
        worth = min(maximum, worth + worth_step(value, values[:i]))
    return worth
