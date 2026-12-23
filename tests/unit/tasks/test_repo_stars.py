from datetime import date, datetime, timedelta
from unittest import TestCase, mock

from gitmostwanted.app import db
from gitmostwanted.lib.bigquery.queries import stars_by_repo_daily as query_stars_by_repo
from gitmostwanted.models.repo import Repo, RepoStars
from gitmostwanted.tasks.repo_stars import stars_mature


class TasksRepoStarsTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    @mock.patch('gitmostwanted.tasks.repo_stars.results_of', return_value=[])
    @mock.patch('gitmostwanted.tasks.repo_stars.Job')
    @mock.patch('gitmostwanted.tasks.repo_stars.bigquery')
    @mock.patch('gitmostwanted.tasks.repo_stars.queries.stars_by_repo_daily')
    def test_stars_mature_candidates(self, fake_query, *_):
        now = datetime.now()
        for repo_id, mature, stars, checked_days_ago in (
            (21, True, 5000, 1),    # mature: picked first despite being checked recently
            (22, False, 500, 9),    # not mature yet, enough stars: picked after mature ones
            (23, False, 10, 10),    # not mature yet, too few stars: never picked
            (24, True, 5000, 5),
        ):
            db.session.add(Repo(
                id=repo_id, full_name='org/r{}'.format(repo_id), name='r', mature=mature,
                html_url='https://example.com', created_at=now, stargazers_count=stars,
                checked_at=now - timedelta(days=checked_days_ago)
            ))
        db.session.commit()

        stars_mature(28, 2)  # the daily budget is respected
        fake_query.assert_called_once()  # a query is billed by days, not by repositories
        self.assertEqual(fake_query.call_args.args[0], [24, 21])
        self.assertEqual(fake_query.call_args.kwargs, {
            'date_from': date.today() - timedelta(days=28),
            'date_to': date.today() - timedelta(days=1)
        })

        fake_query.reset_mock()
        stars_mature(28)
        self.assertEqual(fake_query.call_args.args[0], [22])
        db.session.expire_all()  # the task commits through its own session
        self.assertEqual(db.session.get(Repo, 22).status, 'unknown')
        self.assertEqual(db.session.get(Repo, 23).status, 'new')
        Repo.query.delete()
        db.session.commit()

    @mock.patch('gitmostwanted.tasks.repo_stars.results_of')
    @mock.patch('gitmostwanted.tasks.repo_stars.Job')
    @mock.patch('gitmostwanted.tasks.repo_stars.bigquery')
    def test_stars_mature_stores_rows_by_repository(self, _, fake_job, fake_results):
        for repo_id in (31, 32):
            db.session.add(Repo(
                id=repo_id, full_name='o/r', name='r', mature=True, status='new',
                html_url='https://example.com', created_at=datetime.now()
            ))
        db.session.add(RepoStars(repo_id=31, year=2026, day=1, stars=9))  # left from a former run
        db.session.commit()
        fake_results.return_value = [['31', '5', '2026', '1'], ['32', '7', '2026', '2']]

        stars_mature(28)

        db.session.expire_all()
        self.assertEqual(
            [(s.repo_id, s.day, s.stars) for s in RepoStars.query.order_by(RepoStars.repo_id)],
            [(31, 1, 5), (32, 2, 7)]
        )
        fake_job.reset_mock()
        stars_mature(28)  # nothing is left to measure, nothing to pay for
        fake_job.assert_not_called()
        RepoStars.query.delete()
        Repo.query.delete()
        db.session.commit()

    def test_query_stars_by_repo(self):
        yt = datetime.now() - timedelta(days=1)
        now = datetime.now()
        repo_id = 12
        query = query_stars_by_repo([repo_id, 13], now, yt)
        self.assertIn(
            "_TABLE_SUFFIX BETWEEN '{}' AND '{}'".format(
                now.strftime('%Y%m%d')[1:], yt.strftime('%Y%m%d')[1:]
            ),
            query
        )
        self.assertIn('repo.id IN (12, 13)', query)
        self.assertIn("COUNTIF(type = 'ForkEvent') * 3", query)
        self.assertIn("COUNTIF(type IN ('IssuesEvent', 'DiscussionEvent')) * 2", query)
        self.assertIn("COUNTIF(type IN ('WatchEvent', 'IssueCommentEvent')) + 1", query)
        self.assertIn("COUNTIF(type IN ('ReleaseEvent', 'PublicEvent')) * 5", query)
        self.assertIn("'PullRequestEvent', 'PullRequestReviewEvent', 'MemberEvent'", query)
        self.assertIn("COUNTIF(type = 'GollumEvent') * 2", query)
        self.assertIn('SQRT(', query)
        self.assertNotIn('AND type IN', query)
        for event in (
            'PushEvent', 'CreateEvent', 'IssuesEvent', 'PullRequestReviewCommentEvent',
            'ReleaseEvent', 'GollumEvent', 'MemberEvent', 'DiscussionEvent',
            'PullRequestEvent', 'DeleteEvent', 'PullRequestReviewEvent', 'IssueCommentEvent',
            'WatchEvent', 'ForkEvent', 'PublicEvent', 'CommitCommentEvent'
        ):
            self.assertIn(event, query)
