"""
The "worth" of a repository follows its activity rank among the other repositories (#239).

Activity values are not comparable over time: GH Archive lost most event types after 2025-05-23
(gharchive.org issue 310), so absolute values collapsed for every repository at once, and a
value close to zero means "no events observed" rather than "no activity". A repository is
therefore ranked against the repositories measured in the same period, and near-zero values
are treated as "no signal". The thresholds are calibrated on the 2019-2024 history and were
validated on the production history (2015-2026) before being used.
"""
from bisect import bisect_left, bisect_right
from datetime import date
from statistics import median

OUTAGE = date(2025, 5, 23)  # absolute values are not comparable across this day
PEERS_DAYS = 60       # repositories measured within this period are the peers of a value
SIGNAL_FLOOR = 0.1    # below it: no signal (0.1% of the values in 2019-2024, 56% in 2026)
HOPELESS = 11         # bottom 11% is "hopeless", what "value < 1" meant in 2019-2024
GAIN = 42             # no gain below it, the band where the former rule netted zero
DECLINE = 20          # points below its own median rank that count as a decline
BASELINE = 12         # measurements in that median


def percentile(value: float, peers: list):
    """The mid-rank percentile of `value` among sorted `peers`, None if there is no signal."""
    if value < SIGNAL_FLOOR:
        return None
    if not peers:
        return 50.0
    lo, hi = bisect_left(peers, value), bisect_right(peers, value)
    return 100 * (lo + (hi - lo) / 2) / len(peers)


def is_hopeless(rank) -> bool:
    return rank is None or rank < HOPELESS


def worth_step(ranks: list) -> int:
    """The worth change for the newest of `ranks` (percentiles, oldest first, None = no signal)."""
    if ranks[-1] is None:
        return 0
    known = [r for r in ranks if r is not None]
    if known[-1] < HOPELESS:
        return -1
    if len(known) > 3 and known[-1] < median(known[-1 - BASELINE:-1]) - DECLINE:
        return -1
    return 1 if known[-1] >= GAIN else 0
