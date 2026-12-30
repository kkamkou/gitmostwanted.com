import re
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
            self.assertIn('--rank: 100', body)  # the highest score of its wall
            self.assertIn('score 5', body)
            self.assertNotIn('id="case"', body)
            body = self._get('/trending/?lang=Python&case=org/one')
            self.assertIn('id="case"', body)
            self.assertIn('/topic/gpu/', body)

    def test_details_page(self):
        body = self._get('/repository/org/one')
        self.assertIn('<title>org/one - GitHub Explore</title>', body)
        self.assertEqual(body.count('<li class="is-gain"'), 2)
        self.assertEqual(body.count('<li class="is-loss"'), 1)
        self.assertIn('no signal', body)
        self.assertEqual(body.count('<li class="stack '), 5)
        self.assertNotIn('class="history"', body)  # the stacks show everything
        self.assertLess(body.index('/repository/org/three'), body.index('/repository/org/two'))
        self.assertNotIn('org/gone', body)
        self.assertIn('score 4.5', self._get('/repository/org/one?chart=raw'))
        self.assertIn('Not ranked yet', self._get('/repository/org/two'))
        self.assertEqual(self.app.get('/repository/org/none').status_code, 404)

    def test_details_page_keeps_the_long_history(self):
        for i in range(20):
            db.session.add(RepoMean(
                repo_id=2, value=i, percentile=None if i == 3 else i,
                created_at=date(2025, 1, 1) + timedelta(days=30 * i)
            ))
        db.session.commit()
        body = self._get('/repository/org/two')
        self.assertIn('All 20 checks since January 2025', body)
        self.assertEqual(body.count('data-tip='), 19)
        self.assertEqual(body.count('class="chart-rule'), 2)
        body = self._get('/repository/org/two?chart=raw')
        self.assertEqual(body.count('data-tip='), 20)
        self.assertNotIn('class="chart-rule', body)

    def test_details_page_links_back_to_the_list(self):
        for referrer, is_shown in (
            ('http://localhost/top/stars/?lang=Go', True), ('https://evil.example.com/', False),
            ('http://localhost/repository/org/two', False), (None, False)
        ):
            body = self.app.get(
                '/repository/org/one', headers={'Referer': referrer} if referrer else {}
            ).data.decode('utf-8')
            self.assertEqual('Back to the list' in body, is_shown, referrer)

    def test_details_page_shows_the_rating(self):
        self.assertIn('Log in to rate', self._get('/repository/org/one'))
        self._login()
        self.assertNotIn('attitude active-', self._get('/repository/org/one'))
        self.app.post('/attitude/1/neutral')
        self.assertIn('attitude active-neutral', self._get('/repository/org/one'))

    def test_outfit_shows_the_rating_or_the_stars(self):
        self._login()
        symbols = set(re.findall('id="(.+?)"', self._get('/static/images/suspects.svg')))
        for attitude, stars, look in (
            (None, 49999, 'g1'), (None, 50000, 'g2'), (None, 100000, 'g3'), (None, 200000, 'g4'),
            ('neutral', 200000, 'g4'), ('like', 200000, 'like'), ('dislike', 200000, 'dislike')
        ):
            db.session.get(Repo, 1).stargazers_count = stars
            db.session.commit()
            if attitude:
                self.app.post('/attitude/1/' + attitude)
            body = self._get('/repository/org/one') + self._get('/?case=org/one&term=org/one')
            self.assertEqual(set(re.findall('data-look="(.+?)"', body)), {look})
            used = set(re.findall(r'suspects\.svg\?v=\d+#(.+?)"', body))
            self.assertIn('coat-' + look, used)
            self.assertLessEqual(used, symbols)

    def test_details_page_prefers_the_live_repository(self):
        db.session.add_all([
            repo(5, 'org/twice', status='deleted', description='old'),
            repo(6, 'org/twice', description='live'),
            repo(7, 'org/thrice', description='live'),
            repo(8, 'org/thrice', status='deleted', description='old')
        ])
        db.session.commit()
        for name in ('org/twice', 'org/thrice'):
            self.assertIn('<p class="case-about">live</p>', self._get('/repository/' + name))

    def test_empty_list(self):
        self.assertIn('No repositories yet', self._get('/trending/year/'))
        self.assertIn('No repositories matched', self._get('/trending/year/?term=x'))

    def _open_case(self, url):
        body = self._get(url)
        cases = re.findall('aria-label="Case file of ([^"]+)"', body)
        picked = re.findall('is-picked[^>]*>\\s*<a href="[^"]*" title="([^":]+)', body)
        self.assertEqual(cases, picked)
        return cases[0] if cases else None

    def test_case_on_top(self):
        self.assertEqual(self._open_case('/?case=org/two'), 'org/two')
        self.assertEqual(self._open_case('/topic/gpu/?case=org/three'), 'org/three')
        first = self._open_case('/')
        for name in ('org/unknown', 'org/gone', '', '<script>x'):  # ignored
            self.assertEqual(self._open_case('/?case=' + name), first)
        self.assertNotIn('<script>x', self._get('/?case=<script>x'))
        self.assertIsNone(self._open_case('/?term=nothing&case=org/one'))

    def test_case_must_be_on_the_page(self):
        for i in range(20):
            db.session.add(repo(100 + i, 'org/more{}'.format(i), stargazers_count=200 + i))
        db.session.commit()
        self.assertEqual(self._open_case('/top/stars/?case=org/one'), 'org/more19')
        self.assertEqual(self._open_case('/top/stars/solid/2?case=org/one'), 'org/one')
        self.assertEqual(self._open_case('/?lang=Go&case=org/one'), 'org/three')

    def test_case_on_ratings(self):
        self._login()
        self.app.post('/attitude/1/like')
        self.assertIsNone(self._open_case('/attitude/like'))
        self.assertIsNone(self._open_case('/attitude/like?case=org/two'))
        self.assertEqual(self._open_case('/attitude/like?case=org/one'), 'org/one')
        self.assertNotIn('id="case"', self._get('/unchecked/?case=org/two'))

    def test_case_keeps_the_filters_and_does_not_leak(self):
        for i in range(20):
            db.session.add(repo(100 + i, 'org/more{}'.format(i), stargazers_count=200 + i))
        db.session.commit()
        body = self._get('/top/stars/?lang=Python&term=org%2F&case=org/more3&_external=1')
        links = re.findall('<a href="([^"]+)" title="org/more4"', body)
        self.assertEqual(
            links, ['/top/stars/?lang=Python&amp;term=org/&amp;case=org/more4&amp;_external=1#case']
        )
        rest = re.sub('<a href="[^"]+#case"', '', body)  # pages, filters, languages and topics
        self.assertIn('/top/stars/solid/2?lang=Python', rest)
        self.assertNotIn('case=', rest)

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
