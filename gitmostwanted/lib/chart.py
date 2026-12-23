"""
Coordinates for the inline SVG charts: percents of the chart box, y points down.
"""
from datetime import date
from math import ceil

from gitmostwanted.lib.worth import OUTAGE

SPARK_SPAN = 20  # rank points; a smaller change must not look like a dramatic one


def sparkline(ranks: list) -> str:
    """The points of an SVG polyline, empty if there is not enough signal for a line."""
    known = [(i, r) for i, r in enumerate(ranks or []) if r is not None]
    if len(known) < 2:
        return ''
    low, high = min(r for _, r in known), max(r for _, r in known)
    span = max(high - low, SPARK_SPAN)
    bottom = (low + high - span) / 2
    return ' '.join(
        '{:.1f},{:.1f}'.format(100 * i / (len(ranks) - 1), 90 - 80 * (r - bottom) / span)
        for i, r in known
    )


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
