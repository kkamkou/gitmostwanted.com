from datetime import date
from unittest import TestCase

from gitmostwanted.lib.chart import sparkline, timeline


class LibChartTestCase(TestCase):
    def test_sparkline_needs_two_known_ranks(self):
        for ranks in (None, [], [50], [None, 50, None]):
            self.assertEqual(sparkline(ranks), '')

    def test_sparkline_skips_checks_without_signal(self):
        self.assertEqual(sparkline([0, None, 100]), '0.0,90.0 100.0,10.0')

    def test_sparkline_does_not_exaggerate_small_changes(self):
        self.assertEqual(sparkline([97, 97]), '0.0,50.0 100.0,50.0')
        self.assertEqual(sparkline([97, 98]), '0.0,52.0 100.0,48.0')

    def test_timeline(self):
        chart = timeline([(date(2024, 1, 1), 0), (date(2026, 1, 1), 50)], 100)
        self.assertEqual([p[:2] for p in chart['points']], [(0, 100), (100, 50)])
        self.assertEqual(chart['ticks'], [(100, 0), (75, 25), (50, 50), (25, 75), (0, 100)])
        self.assertEqual([label for _, label in chart['dates']], [2025, 2026])
        self.assertTrue(50 < chart['outage'] < 100)

    def test_timeline_short_history(self):
        chart = timeline([(date(2025, 3, 1), 0), (date(2025, 4, 1), 0)])
        self.assertEqual(chart['dates'], [(0, 'Mar 2025'), (100, 'Apr 2025')])
        self.assertEqual(chart['ticks'][-1], (0, 4))
        self.assertIsNone(chart['outage'])
        self.assertEqual(
            timeline([(date(2026, 3, 1), 9), (date(2026, 4, 1), 5)])['outage'], 0
        )
