from datetime import date, datetime, timedelta
from unittest import TestCase

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo, RepoMean, RepoTopics
from gitmostwanted.models.report import ReportAllWeekly
from gitmostwanted.models.user import User, UserAttitude
from gitmostwanted.web import app


def repo(repo_id, name, **kwargs):
    fields = {
        'html_url': 'https://github.com/' + name, 'created_at': datetime.now(), 'mature': True,
        'worth': 9, 'stargazers_count': 100, 'language': 'Python', 'status': 'promising'
    }
    return Repo(id=repo_id, full_name=name, name=name.split('/')[1], **{**fields, **kwargs})


class WebListsTestCase(TestCase):
    def setUp(self):
        db.create_all()
        db.session.add_all([
            repo(1, 'org/one', topics=[
                RepoTopics(id=1, title='ml'), RepoTopics(id=2, title='gpu')
            ]),
            repo(2, 'org/two', topics=[RepoTopics(id=3, title='ml')], status='hopeless'),
            repo(3, 'org/three', language='Go', topics=[
                RepoTopics(id=4, title='ml'), RepoTopics(id=5, title='gpu')
            ]),
            repo(4, 'org/gone', status='deleted', topics=[RepoTopics(id=6, title='ml')]),
            User(id=7, github_id=7, username='u7')
        ])
        for i, rank in enumerate([None, 90, 95, 40, 5]):
            db.session.add(RepoMean(
                repo_id=1, value=i + 0.5, percentile=rank,
                created_at=date.today() - timedelta(days=30 * (4 - i))
            ))
        db.session.commit()
        self.app = app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()

    def _get(self, url):
        res = self.app.get(url)
        self.assertEqual(res.status_code, 200, url)
        return res.data.decode('utf-8')

    def _login(self):
        with self.app.session_transaction() as sess:
            sess['user_id'] = 7

    def test_filters_and_counts(self):
        body = self._get('/?lang=Go')
        self.assertIn('org/three', body)
        self.assertNotIn('org/one', body)
        self.assertIn('data-found="1"', body)
        self.assertIn('1 of 3 repositories', body)
        self.assertIn('name="lang" value="Python"', body)  # other languages stay available

        body = self._get('/?lang=Go&status=hopeless')
        self.assertIn('data-found="0"', body)
        self.assertIn('solid/1?status=hopeless"', body)  # removes only the language
        self.assertIn('solid/1?lang=Go"', body)

        for lang in ('All', ''):
            self.assertIn('data-found="3"', self._get('/?lang=' + lang))

    def test_filter_values_are_escaped(self):
        self.assertNotIn('<script>x', self._get('/?lang=<script>x&term=<script>x'))

    def test_top_keeps_path_groups_replaceable(self):
        self.assertIn(
            'data-url="/topic/ml/__sort_by__/__filter_worth_by__/1"', self._get('/topic/ml/')
        )

    def test_trending(self):
        db.session.add(ReportAllWeekly(id=1, cnt_watch=5))
        db.session.commit()
        for logged_in in (False, True):
            if logged_in:
                self._login()
            body = self._get('/trending/?lang=Python')
            self.assertIn('data-found="1"', body)
            self.assertIn('<polyline', body)
            self.assertIn('/topic/gpu/', body)

    def test_details_page(self):
        body = self._get('/repository/org/one')
        self.assertIn('<title>org/one - GitHub Explore</title>', body)
        self.assertEqual(body.count('<li class="is-gain"'), 2)
        self.assertEqual(body.count('<li class="is-loss"'), 1)
        self.assertIn('no signal', body)
        self.assertEqual(body.count('data-tip='), 4)
        self.assertLess(body.index('/repository/org/three'), body.index('/repository/org/two'))
        self.assertNotIn('org/gone', body)
        self.assertEqual(self._get('/repository/org/one?chart=raw').count('data-tip='), 5)
        self.assertIn('not enough measurements', self._get('/repository/org/two'))
        self.assertEqual(self.app.get('/repository/org/none').status_code, 404)

    def test_details_by_id_redirects(self):
        res = self.app.get('/repository/details/1')
        self.assertEqual((res.status_code, res.location), (301, '/repository/org/one'))
        self.assertEqual(self.app.get('/repository/details/99').status_code, 404)

    def test_trends_keep_the_last_checks(self):
        for i in range(20):
            db.session.add(RepoMean(
                repo_id=2, value=1, percentile=i, created_at=date.today() - timedelta(days=i * 20)
            ))
        db.session.commit()
        self.assertEqual(RepoMean.trends([2, 3]), {2: list(range(11, -1, -1))})

    def test_rating_can_be_undone(self):
        self.assertEqual(self.app.delete('/attitude/1').status_code, 403)
        self._login()
        db.session.add_all([
            User(id=8, github_id=8, username='u8'),
            UserAttitude(user_id=8, repo_id=1, attitude='like')
        ])
        db.session.commit()

        self.assertIn('data-name="org/one"', self._get('/unchecked/'))
        self.app.post('/attitude/1/like')
        self.assertNotIn('data-name="org/one"', self._get('/unchecked/'))
        self.assertEqual(self.app.delete('/attitude/1').get_json(), {'attitude': None})
        self.assertIn('data-name="org/one"', self._get('/unchecked/'))
        self.assertEqual([a.user_id for a in UserAttitude.query.all()], [8])

    def test_retired_repositories_are_not_offered_for_rating(self):
        self._login()
        self.assertNotIn('org/gone', self._get('/unchecked/'))
