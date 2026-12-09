from unittest import TestCase

from gitmostwanted.lib.worth import worth_from_history, worth_step


class LibWorthTestCase(TestCase):
    def test_step(self):
        for curr, previous, step in (
            (0.5, [100, 100, 100], -3),  # dead
            (0, [], -3),
            (50, [], 1),                 # first measurement of an active repo
            (100, [100, 100, 100], 1),   # holding steady
            (91, [100, 100, 100], 1),    # within 10% of the baseline
            (120, [100, 100, 100], 1),   # growing
            (80, [100, 100, 100], -1),
            (70, [100, 100, 100], -2),
            (50, [100, 100, 100], -2),
            (35, [100, 100, 100], -4),
            (5, [100, 100, 100], -4),    # the loss is capped
            (90, [10, 10, 100, 100, 100], 1),  # only the last 3 months are the baseline
            (5, [0.5, 0.5], 1),          # revival of a dead repo
        ):
            self.assertEqual(worth_step(curr, previous), step, (curr, previous))

    def test_history(self):
        self.assertEqual(worth_from_history([], 3, 10), 3)
        self.assertEqual(worth_from_history([100] * 20, 3, 10), 10)  # capped
        # steady months reach the cap; then -10% a month: the 1st drop is within 10% of the
        # baseline (+1, capped), each of the next 5 is ~19% below the 3-month baseline (-1)
        declining = [100] * 10 + [100 * 0.9 ** i for i in range(1, 7)]
        self.assertEqual(worth_from_history(declining, 3, 10), 5)
        self.assertEqual(worth_from_history([100, 100, 0.5], 3, 10), 2)
