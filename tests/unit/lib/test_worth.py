from unittest import TestCase

from gitmostwanted.lib.worth import is_hopeless, percentile, worth_step


class LibWorthTestCase(TestCase):
    def test_percentile(self):
        peers = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        self.assertEqual(percentile(0.5, peers), 0)
        self.assertEqual(percentile(5.5, peers), 50)
        self.assertEqual(percentile(11, peers), 100)
        self.assertEqual(percentile(5, peers), 45)          # ties share the middle of their block
        self.assertEqual(percentile(2, [2, 2, 2, 2]), 50)
        self.assertEqual(percentile(3, []), 50)             # nothing to compare with
        self.assertIsNone(percentile(0.09, peers))          # no signal
        self.assertIsNone(percentile(0, peers))

    def test_step(self):
        for history, step in (
            ([None], 0),                    # no signal: no information, no change
            ([90, 90, 90, None], 0),
            ([5], -1),                      # hopeless (bottom 11%)
            ([90] * 6 + [8], -1),           # hopeless, no escalation
            ([90] * 12 + [65], -1),         # 25 points below its own 12-month median
            ([90] * 12 + [75], 1),          # within 20 points: holding its position
            ([30] * 12 + [35], 0),          # lower ranks neither gain nor lose
            ([50, 50], 1),
            ([90] * 12 + [None] * 5 + [60], -1),  # unknown measurements are skipped
            ([90, 90, 60], 1),              # too short a history to judge a decline
        ):
            self.assertEqual(worth_step(history), step, history)

    def test_hopeless(self):
        self.assertTrue(is_hopeless(None))
        self.assertTrue(is_hopeless(10.9))
        self.assertFalse(is_hopeless(11))
