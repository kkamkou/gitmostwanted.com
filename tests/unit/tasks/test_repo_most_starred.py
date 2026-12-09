from unittest import TestCase
from unittest.mock import ANY, patch

import arrow

from gitmostwanted.tasks.repo_most_starred import (
    most_starred_day, most_starred_week, most_starred_month, most_starred_quarter,
    most_starred_year, most_starred_by_span, previous_span
)


class TasksRepoMostStarredTestCase(TestCase):
    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_most_starred_day(self, mock_sync):
        most_starred_day()
        mock_sync.assert_called_once()
        args, _ = mock_sync.call_args
        self.assertEqual(args[0], 'ReportAllDaily')
        self.assertIn("COUNTIF(type = 'ForkEvent') * 3", args[1])
        self.assertIn('SQRT(', args[1])
        self.assertNotIn("WHERE type = 'WatchEvent'", args[1])

    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_most_starred_by_span(self, mock_sync):
        most_starred_by_span('ReportAllQuarterly', 'quarter')
        mock_sync.assert_called_once()
        args, _ = mock_sync.call_args
        self.assertEqual(args[0], 'ReportAllQuarterly')
        self.assertIn('_TABLE_SUFFIX BETWEEN', args[1])
        self.assertIn("COUNTIF(type = 'ForkEvent') * 3", args[1])
        self.assertIn('SQRT(', args[1])
        self.assertNotIn("type = 'WatchEvent'\n", args[1])
        for event in (
            'PushEvent', 'CreateEvent', 'IssuesEvent', 'PullRequestReviewCommentEvent',
            'ReleaseEvent', 'GollumEvent', 'MemberEvent', 'DiscussionEvent',
            'PullRequestEvent', 'DeleteEvent', 'PullRequestReviewEvent', 'IssueCommentEvent',
            'WatchEvent', 'ForkEvent', 'PublicEvent', 'CommitCommentEvent'
        ):
            self.assertIn(event, args[1])

    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_by_span')
    def test_most_starred_tasks(self, mock_by_span):
        most_starred_week()
        mock_by_span.assert_called_with('ReportAllWeekly', 'week')

        most_starred_month()
        mock_by_span.assert_called_with('ReportAllMonthly', 'month', ANY)

        most_starred_quarter()
        mock_by_span.assert_called_with('ReportAllQuarterly', 'quarter', ANY)

        most_starred_year()
        mock_by_span.assert_called_with('ReportAllYearly', 'year', ANY)

    def test_previous_span(self):
        # the long spans run a few days into the next period, they must still cover the previous one
        for now, span, expected in (
            ('2026-01-01T09:00:00', 'month', '2025-12-31'),
            ('2026-01-02T09:00:00', 'quarter', '2025-12-31'),
            ('2026-01-03T09:00:00', 'year', '2025-12-31'),
            ('2026-04-02T09:00:00', 'quarter', '2026-03-31'),
        ):
            with patch('gitmostwanted.tasks.repo_most_starred.arrow.utcnow',
                       return_value=arrow.get(now)):
                self.assertEqual(previous_span(span).format('YYYY-MM-DD'), expected)

    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_most_starred_by_span_anchor(self, mock_sync):
        most_starred_by_span('ReportAllYearly', 'year', arrow.get('2025-12-31'))
        self.assertIn("BETWEEN '0250101' AND '0251231'", mock_sync.call_args[0][1])
