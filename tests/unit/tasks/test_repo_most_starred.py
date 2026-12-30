from unittest import TestCase
from unittest.mock import patch

import arrow
from sqlalchemy.exc import DataError

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo
from gitmostwanted.models.report import ReportAllWeekly
from gitmostwanted.tasks import repo_most_starred

from gitmostwanted.tasks.repo_most_starred import (
    most_starred_week, most_starred_month, most_starred_quarter, most_starred_year,
    most_starred_by_span, most_starred_sync, previous_span
)


class TasksRepoMostStarredTestCase(TestCase):
    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_most_starred_by_span(self, mock_sync):
        most_starred_by_span('ReportAllQuarterly', 'quarter', arrow.get('2026-03-31'))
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
        mock_by_span.assert_called_with('ReportAllWeekly', 'week', previous_span('week'))

        most_starred_month()
        mock_by_span.assert_called_with('ReportAllMonthly', 'month', previous_span('month'))

    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_long_spans_are_rolling(self, mock_sync):
        for now, task, model, expected in (
            ('2027-01-04T10:00:00', most_starred_quarter, 'ReportAllQuarterly',
             "BETWEEN '0261006' AND '0270103'"),
            ('2027-01-02T09:00:00', most_starred_year, 'ReportAllYearly',
             "BETWEEN '0260101' AND '0261231'"),
            ('2028-03-31T09:00:00', most_starred_year, 'ReportAllYearly',  # any day, a leap year
             "BETWEEN '0270301' AND '0280229'"),
        ):
            with patch('gitmostwanted.tasks.repo_most_starred.arrow.utcnow',
                       return_value=arrow.get(now)):
                task()
            self.assertEqual(mock_sync.call_args[0][0], model)
            self.assertIn(expected, mock_sync.call_args[0][1])

    def test_previous_span(self):
        for now, span, expected in (
            ('2026-12-21T08:00:00', 'week', '2026-12-20'),  # Monday: the whole last week
            ('2026-01-01T09:00:00', 'month', '2025-12-31'),
            ('2026-04-02T09:00:00', 'month', '2026-03-31'),
        ):
            with patch('gitmostwanted.tasks.repo_most_starred.arrow.utcnow',
                       return_value=arrow.get(now)):
                self.assertEqual(previous_span(span).format('YYYY-MM-DD'), expected)

    @patch('gitmostwanted.tasks.repo_most_starred.most_starred_sync')
    def test_most_starred_by_span_anchor(self, mock_sync):
        most_starred_by_span('ReportAllYearly', 'year', arrow.get('2025-12-31'))
        self.assertIn("BETWEEN '0250101' AND '0251231'", mock_sync.call_args[0][1])


class TasksRepoMostStarredSyncTestCase(TestCase):
    def setUp(self):
        db.create_all()
        db.session.add(ReportAllWeekly(repo=self._repo(1, status='deleted', worth=-1), cnt_watch=5))
        db.session.commit()

    def tearDown(self):
        db.session.rollback()
        db.drop_all()

    def _repo(self, repo_id, **kwargs):
        return Repo(
            id=repo_id, full_name='o/r', name='r', html_url='https://example.com',
            created_at=arrow.utcnow().naive, **kwargs
        )

    def _sync(self, rows, info):
        with patch.object(repo_most_starred, 'bigquery'), patch.object(repo_most_starred, 'Job'), \
                patch.object(repo_most_starred, 'results_of', return_value=rows), \
                patch.object(repo_most_starred, 'repo_info_by_id', side_effect=info):
            most_starred_sync('ReportAllWeekly', 'query')

    def _report(self):
        db.session.expire_all()
        return [(r.id, r.cnt_watch) for r in ReportAllWeekly.query.order_by(ReportAllWeekly.id)]

    def _info(self, repo_id):
        return {
            'id': int(repo_id), 'name': 'r', 'full_name': 'o/r{}'.format(repo_id), 'language': None,
            'html_url': 'https://example.com', 'homepage': None, 'description': None,
            'created_at': '2024-01-15T10:00:00Z'
        }, 200

    def test_former_report_is_kept_without_github(self):
        for code in (401, 429, 502):
            with self.assertRaises(RuntimeError):
                self._sync([['2', '9']], lambda _: (None, code))
            db.session.rollback()
            self.assertEqual(self._report(), [(1, 5)])

    def test_report_is_replaced_and_retired_repository_returns(self):
        self._sync([['1', '9'], ['2', '8'], ['3', '7']],
                   lambda i: (None, 404) if i == '3' else self._info(i))
        self.assertEqual(self._report(), [(1, 9), (2, 8)])
        repo = db.session.get(Repo, 1)
        self.assertEqual((repo.status, repo.worth), ('new', 3))

    def test_broken_repository_is_skipped(self):
        origin = repo_most_starred.import_repo

        def fake(model, info, cnt):
            if info['id'] == 2:
                raise DataError('', {}, Exception('too long'))
            origin(model, info, cnt)

        with patch.object(repo_most_starred, 'import_repo', fake):
            self._sync([['2', '9'], ['3', '8']], self._info)
        self.assertEqual(self._report(), [(3, 8)])
