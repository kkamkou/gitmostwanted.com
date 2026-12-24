"""
The stacks of paper of a case file, and the coordinates of its line chart:
percents of the chart box, y points down.
"""
from datetime import date
from math import ceil

from gitmostwanted.lib.worth import BASELINE, OUTAGE, worth_step

FALL = 10  # rank points since the last known check that are worth a note


def checks(means: list, is_raw: bool = False) -> list:
    """The newest BASELINE of `means` (RepoMean, oldest first) as the stacks of macros/desk.html."""
    ranks = [m.percentile for m in means]
    first = max(0, len(means) - BASELINE)
    top = max((m.value for m in means[first:]), default=0) or 1
    result = []
    for i, mean in enumerate(means[first:], first):
        rank, before = ranks[i], next((r for r in reversed(ranks[:i]) if r is not None), None)
        fell = None not in (rank, before) and before - rank >= FALL
        result.append({
            'day': mean.created_at,
            'rank': rank,
            'value': mean.value if is_raw else rank,
            'height': 100 * mean.value / top if is_raw else rank,
            'step': worth_step(ranks[:i + 1]),
            'before': before if fell and not is_raw else None
        })
    return result


def timeline(points: list, top: int = None) -> dict:
    """The chart of (date, value) pairs, oldest first; `top` is the end of the value axis."""
    top = top or 4 * ceil(max(v for _, v in points) / 4) or 4
    first, last = points[0][0], points[-1][0]
    days = (last - first).days or 1

    def x_of(day):
        return round(100 * (day - first).days / days, 2)

    years = [date(y, 1, 1) for y in range(first.year + 1, last.year + 1)]
    return {
        'points': [(x_of(d), round(100 - 100 * v / top, 2), d, v) for d, v in points],
        'ticks': [(100 - 25 * i, top * i // 4) for i in range(5)],
        'dates': [(x_of(d), d.year) for d in years] if len(years) > 1 else
                 [(x_of(d), d.strftime('%b %Y')) for d in (first, last)],
        'outage': max(0, x_of(OUTAGE)) if last > OUTAGE else None
    }
