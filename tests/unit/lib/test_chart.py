from datetime import date, timedelta
from types import SimpleNamespace
from unittest import TestCase

from gitmostwanted.lib.chart import checks, timeline


class LibChartTestCase(TestCase):
    def _means(self, *ranks, values=None):
        return [
            SimpleNamespace(created_at=date(2025, 1, 1) + timedelta(30 * i), percentile=r, value=v)
            for i, (r, v) in enumerate(zip(ranks, values or [1.0] * len(ranks)))
        ]

    def test_checks_of_nothing(self):
        self.assertEqual(checks([]), [])
        self.assertEqual(checks([], is_raw=True), [])

    def test_checks_are_the_newest_twelve_oldest_first(self):
        result = checks(self._means(*range(50, 70)))
        self.assertEqual([c['value'] for c in result], list(range(58, 70)))
        self.assertEqual([c['height'] for c in result], list(range(58, 70)))
        self.assertLess(result[0]['day'], result[-1]['day'])

    def test_checks_follow_the_whole_history(self):
        # 60 is a decline only for those who know that the usual rank was 95
        result = checks(self._means(*[95] * 13, *[60] * 12))
        self.assertEqual(result[0]['step'], -1)
        self.assertEqual(result[0]['before'], 95)
        self.assertEqual([c['step'] for c in checks(self._means(60, 60))], [1, 1])

    def test_checks_note_a_fall_since_the_last_known_rank(self):
        result = checks(self._means(90, None, 80, 71, 5, 50))
        self.assertEqual([c['before'] for c in result], [None, None, 90, None, 71, None])
        self.assertEqual([c['step'] for c in result], [1, 0, 1, 1, -1, -1])
        self.assertEqual((result[1]['value'], result[1]['height']), (None, None))

    def test_checks_of_the_raw_score(self):
        result = checks(self._means(None, 90, 10, values=[0.0, 40.0, 10.0]), is_raw=True)
        self.assertEqual([c['value'] for c in result], [0.0, 40.0, 10.0])
        self.assertEqual([c['height'] for c in result], [0, 100, 25])
        self.assertEqual([c['rank'] for c in result], [None, 90, 10])
        self.assertEqual([c['before'] for c in result], [None, None, None])
        self.assertEqual(checks(self._means(None, values=[0.0]), is_raw=True)[0]['height'], 0)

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
