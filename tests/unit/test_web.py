import json
import re
from datetime import datetime
from unittest import TestCase, mock, skipIf

import flask
import responses

from gitmostwanted.app import db
from gitmostwanted.blueprints.user_oauth import login, oauth, url_next, user_get_or_create
from gitmostwanted.models.repo import Repo, RepoMean, RepoTopics
from gitmostwanted.models.user import User
from gitmostwanted.web import app


class WebTestCase(TestCase):
    def setUp(self):
        self.app = app.test_client()

    def tearDown(self):
        db.session.remove()

    @classmethod
    def setUpClass(cls):
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    def test_homepage(self):
        self.assertIn(
            '<title>The most interesting repositories (proven) - GitHub Explore</title>',
            self.app.get('/').data.decode('utf-8')
        )

    def test_top_by_topic(self):
        topic = 'python'
        repo_matched = Repo(
            id=101, full_name='org/matched', name='matched', html_url='https://example.com/1',
            created_at=datetime.now(), mature=True, worth=9, stargazers_count=100,
            topics=[RepoTopics(id=1, title=topic)]
        )
        repo_other = Repo(
            id=102, full_name='org/other', name='other', html_url='https://example.com/2',
            created_at=datetime.now(), mature=True, worth=9, stargazers_count=200,
            topics=[RepoTopics(id=2, title='golang')]
        )
        db.session.add_all([repo_matched, repo_other])
        db.session.commit()

        details = self.app.get('/repository/org/matched').data.decode('utf-8')
        self.assertIn('/topic/{}/'.format(topic), details)

        body = self.app.get('/topic/{}/'.format(topic)).data.decode('utf-8')
        self.assertIn(repo_matched.full_name, body)
        self.assertNotIn(repo_other.full_name, body)

        db.session.delete(repo_matched)
        db.session.delete(repo_other)
        db.session.commit()

    def test_top_discovery_and_momentum_ranking(self):
        worth = 8
        velocity = 14.5
        passive = Repo(
            id=103, full_name='org/passive', name='passive', html_url='https://example.com/3',
            created_at=datetime.now(), mature=True, worth=worth,
            stargazers_count=5000, forks_count=10, subscribers_count=5
        )
        emerging = Repo(
            id=104, full_name='org/emerging', name='emerging', html_url='https://example.com/4',
            created_at=datetime.now(), mature=True, worth=worth,
            stargazers_count=300, forks_count=80, subscribers_count=40
        )
        mean = RepoMean(repo_id=emerging.id, value=velocity)
        db.session.add_all([passive, emerging, mean])
        db.session.commit()

        wanted = self.app.get('/').data.decode('utf-8')
        self.assertLess(wanted.index(emerging.full_name), wanted.index(passive.full_name))
        self.assertIn('activity {}'.format(velocity), wanted)

        momentum = self.app.get('/top/momentum/').data.decode('utf-8')
        self.assertIn('The fastest growing repositories (proven)', momentum)
        self.assertLess(momentum.index(emerging.full_name), momentum.index(passive.full_name))

        db.session.delete(mean)
        db.session.delete(passive)
        db.session.delete(emerging)
        db.session.commit()

    def test_top_hides_retired_repositories(self):
        live = Repo(
            id=107, full_name='org/live', name='live', html_url='https://example.com/7',
            created_at=datetime.now(), mature=True, worth=9, stargazers_count=100
        )
        retired = Repo(
            id=108, full_name='org/retired', name='retired', html_url='https://example.com/8',
            created_at=datetime.now(), mature=True, worth=9, stargazers_count=100,
            status='deleted'
        )
        db.session.add_all([live, retired])
        db.session.commit()

        body = self.app.get('/').data.decode('utf-8')
        self.assertIn(live.full_name, body)
        self.assertNotIn(retired.full_name, body)

        for sort_by in ('momentum', 'stars'):
            body = self.app.get('/top/{}/'.format(sort_by)).data.decode('utf-8')
            self.assertIn(live.full_name, body)
            self.assertNotIn(retired.full_name, body)

        db.session.delete(live)
        db.session.delete(retired)
        db.session.commit()

    def test_top_hides_awesome_lists_by_default(self):
        project = Repo(
            id=105, full_name='org/project', name='project', html_url='https://example.com/5',
            created_at=datetime.now(), mature=True, worth=9, stargazers_count=100
        )
        listing = Repo(
            id=106, full_name='org/awesome-things', name='awesome-things', awesome=True,
            html_url='https://example.com/6', created_at=datetime.now(), mature=True,
            worth=9, stargazers_count=100
        )
        db.session.add_all([project, listing])
        db.session.commit()

        body = self.app.get('/').data.decode('utf-8')
        self.assertIn(project.full_name, body)
        self.assertNotIn(listing.full_name, body)
        self.assertIn('name="awesome"', body)  # the filter to show them

        body = self.app.get('/?awesome=1').data.decode('utf-8')
        self.assertIn(project.full_name, body)
        self.assertIn(listing.full_name, body)
        self.assertIn('List</span>', body)
        self.assertIn('name="awesome" value="1" checked', body)  # sort and tier keep the filter

        self.assertNotIn(
            'name="awesome"', self.app.get('/trending/', follow_redirects=True).data.decode('utf-8')
        )

        db.session.delete(project)
        db.session.delete(listing)
        db.session.commit()

    def test_trending_ranges(self):
        for rng in ['week', 'month', 'quarter', 'year']:
            res = self.app.get('/trending/{}'.format(rng), follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertIn('Trending ({})'.format(rng), res.data.decode('utf-8'))

    @skipIf('OAUTH_GITHUB' not in app.config, "Requires GitHub auth")
    def test_login_via_github(self):
        with app.test_request_context():
            resp = login()
            self.assertTrue(resp.headers['Location'].endswith('authorized'))
            self.assertEqual(resp.status_code, 302)

    def test_provide_correct_redirect_url(self):
        env_overrides = dict(HTTP_REFERER='http_referer')
        with app.test_request_context(environ_overrides=env_overrides):
            self.assertTrue(url_next().endswith('http_referer'))
        with app.test_request_context('/?next=url_next'):
            self.assertTrue(url_next().endswith('url_next'))
        with app.test_request_context():
            self.assertIsNone(url_next())
        with app.test_request_context('/?next=https://evil.example.com/'):
            self.assertIsNone(url_next())
        with app.test_request_context(environ_overrides={'HTTP_REFERER': '//evil.example.com'}):
            self.assertIsNone(url_next())

    def test_user_get_or_create_updates_username(self):
        user = user_get_or_create(4242, 'old-name')
        self.assertEqual(user_get_or_create(4242, 'new-name').id, user.id)
        self.assertEqual(db.session.get(User, user.id).username, 'new-name')
        db.session.delete(user)
        db.session.commit()

    def _login(self, client, github_id):
        user = User(github_id=github_id, username='u{}'.format(github_id))
        db.session.add(user)
        db.session.commit()
        with client.session_transaction() as sess:
            sess['user_id'] = user.id
        return user

    def test_profile_remove_requires_post(self):
        with self.app as client:
            user = self._login(client, 2001)
            self.assertEqual(client.get('/profile/remove?im_sure=True').status_code, 405)
            self.assertIsNotNone(db.session.get(User, user.id))
            self.assertEqual(client.post('/profile/remove').status_code, 302)
            db.session.expire_all()
            self.assertIsNone(db.session.get(User, user.id))

    def test_attitude_change_requires_post(self):
        repo = Repo(
            id=201, full_name='org/att', name='att', html_url='https://example.com',
            created_at=datetime.now()
        )
        db.session.add(repo)
        db.session.commit()
        with self.app as client:
            user = self._login(client, 2002)
            self.assertEqual(client.get('/attitude/201/like').status_code, 405)
            res = client.post('/attitude/201/like')
            self.assertEqual(res.status_code, 200)
            self.assertEqual(res.get_json(), {'attitude': 'like'})
        db.session.delete(user)
        db.session.delete(repo)
        db.session.commit()

    def test_github_sync_requests_permissions(self):
        self.assertEqual(self.app.get('/profile/github/sync').status_code, 403)
        with self.app as client:
            user = self._login(client, 2003)
            res = client.get('/profile/github/sync')
            self.assertEqual(res.status_code, 302)
            self.assertEqual(res.headers['Location'], '/oauth/login?scope=public_repo')
            self.assertTrue(flask.session['sync_requested'])
        db.session.delete(user)
        db.session.commit()

    def _authorized(self, client, scope, sync=False):
        token = {'access_token': 'tok', 'scope': scope}
        profile = mock.Mock(ok=True)
        profile.json.return_value = {'id': 3001, 'login': 'octo'}
        with client.session_transaction() as sess:
            sess['sync_requested'] = sync
        with mock.patch.object(oauth.github, 'authorize_access_token', return_value=token), \
                mock.patch.object(oauth.github, 'get', return_value=profile) as fake_get, \
                mock.patch('gitmostwanted.blueprints.user_oauth.repo_starred_star') as fake_task:
            res = client.get('/oauth/authorized')
        fake_get.assert_called_once_with('user', token=token)
        return res, fake_task

    def _cleanup_octo(self):
        User.query.filter_by(github_id=3001).delete()
        db.session.commit()

    def test_authorized_keeps_no_token(self):
        with self.app as client:
            res, fake_task = self._authorized(client, 'user:email')
            self.assertEqual(res.status_code, 302)
            self.assertNotIn('oauth_access_token', flask.session)
            self.assertNotIn('sync_requested', flask.session)
            self.assertEqual(
                flask.session['user_id'], User.query.filter_by(github_id=3001).one().id
            )
            fake_task.delay.assert_not_called()
        self._cleanup_octo()

    def test_authorized_queues_requested_sync(self):
        with self.app as client:
            res, fake_task = self._authorized(client, 'public_repo,user:email', sync=True)
            user = User.query.filter_by(github_id=3001).one()
            user_id, token = fake_task.delay.call_args.args
            self.assertEqual(user_id, user.id)
            self.assertNotIn('tok', token)
            self.assertEqual(res.headers['Location'], '/octo')
            self.assertNotIn('sync_requested', flask.session)
            self.assertIn(
                'Synchronisation is successfully queued',
                client.get('/octo').data.decode('utf-8')
            )
        self._cleanup_octo()

    def test_authorized_cancelled(self):
        res = self.app.get('/oauth/authorized?error=access_denied&state=x', follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn('GitHub login was not completed', res.data.decode('utf-8'))

    def test_https_behind_proxy(self):
        with mock.patch.object(oauth.github, 'authorize_redirect', return_value='') as fake:
            self.app.get('/oauth/login', headers={'X-Forwarded-Proto': 'https'})
        self.assertTrue(fake.call_args.kwargs['redirect_uri'].startswith('https://'))

    def test_static_files_are_cached(self):
        self.assertEqual(self.app.get('/').headers['Cache-Control'], 'no-cache')
        with mock.patch.dict(app.config, SEND_FILE_MAX_AGE_DEFAULT=60):
            res = self.app.get('/static/styles.css')
        self.assertIn('max-age=60', res.headers['Cache-Control'])

    def test_search(self):
        for repo_id, name in ((301, 'facebook/react'), (302, 'golang/go'), (303, 'a_b/c')):
            db.session.add(Repo(
                id=repo_id, full_name=name, name='x', html_url='https://example.com',
                created_at=datetime.now(), mature=True, worth=9
            ))
        db.session.commit()
        for term, expected in (
            ('facebook/react', {'facebook/react'}), ('go', {'golang/go'}), ('_', {'a_b/c'}),
            ('#', set()), ('', {'facebook/react', 'golang/go', 'a_b/c'})
        ):
            body = self.app.get('/', query_string={'term': term}).data.decode('utf-8')
            found = set(re.findall('href="[^"]+#case" title="([^"]+)"', body))
            self.assertEqual(found, expected, term)
        Repo.query.delete()
        db.session.commit()

    def test_huge_page_is_not_found(self):
        self.assertEqual(self.app.get('/top/wanted/solid/' + '9' * 20).status_code, 404)

    def test_error_pages(self):
        flask.g.pop('user', None)
        res = self.app.get('/nosuch')
        self.assertEqual(res.status_code, 404)
        self.assertIn('Page not found', res.data.decode('utf-8'))

        res = self.app.get('/unchecked/?lang=Go')
        self.assertEqual(res.status_code, 403)
        self.assertIn('/oauth/login?next=/unchecked/?lang%3DGo', res.data.decode('utf-8'))

        res = self.app.get('/attitude/1/like')
        self.assertEqual(res.status_code, 405)
        self.assertIn('POST', res.headers['Allow'])

    def test_error_page_of_a_crash_needs_no_database(self):
        app.config['PROPAGATE_EXCEPTIONS'] = False
        try:
            with mock.patch.object(db.session, 'get', side_effect=RuntimeError('secret')):
                with self.app.session_transaction() as sess:
                    sess['user_id'] = 1
                res = self.app.get('/')
        finally:
            app.config['PROPAGATE_EXCEPTIONS'] = None
        self.assertEqual(res.status_code, 500)
        self.assertIn('Internal Server Error</h1>', res.data.decode('utf-8'))
        self.assertNotIn('secret', res.data.decode('utf-8'))

    def test_login_asks_only_for_known_permissions(self):
        for scope, expected in (('public_repo', 'public_repo'), ('repo,delete_repo', None)):
            with mock.patch.object(
                oauth.github, 'authorize_redirect', return_value='ok'
            ) as fake:
                self.app.get('/oauth/login', query_string={'scope': scope})
            self.assertEqual(fake.call_args.kwargs['scope'], expected)

    def test_authorized_sync_without_permissions(self):
        with self.app as client:
            res, fake_task = self._authorized(client, 'user:email', sync=True)
            fake_task.delay.assert_not_called()
            self.assertIn(
                'This action requires additional permissions',
                client.get('/octo').data.decode('utf-8')
            )
        self._cleanup_octo()

    def test_legacy_token_is_removed_from_session(self):
        with self.app as client:
            with client.session_transaction() as sess:
                sess['oauth_access_token'] = ('tok', ['public_repo'])
            client.get('/static/sponsorship/')
            self.assertNotIn('oauth_access_token', flask.session)

    def test_csrf_protection(self):
        # conftest keeps one app context for the whole run, so `g` (and the token cached
        # there by Flask-WTF) is shared between tests; production gets a fresh `g` per request
        flask.g.pop('csrf_token', None)
        app.config['WTF_CSRF_ENABLED'] = True
        try:
            with self.app as client:
                user = self._login(client, 2004)
                res = client.post('/repository', data={'full_name': 'a/b'})
                self.assertEqual(res.status_code, 400)
                self.assertEqual(client.post('/attitude/1/like').status_code, 400)
                self.assertEqual(client.post('/profile/remove').status_code, 400)

                page = client.get('/u2004').data.decode('utf-8')
                token = re.search(r'<meta name="csrf-token" content="([^"]+)"', page).group(1)
                self.assertIn('name="csrf_token" value="{}"'.format(token), page)
                res = client.post('/attitude/1/like', headers={'X-CSRFToken': token})
                self.assertEqual(res.status_code, 404)  # passed CSRF, repo does not exist
        finally:
            app.config['WTF_CSRF_ENABLED'] = False
        db.session.delete(user)
        db.session.commit()

    @responses.activate
    def test_repository_add_github_unavailable(self):
        responses.add(responses.GET, 'https://api.github.com/repos/org/down', status=502, body='')
        with self.app as client:
            user = self._login(client, 2005)
            self.assertIn(
                'GitHub is not available at the moment',
                client.post(
                    '/repository', data={'full_name': 'org/down'}, follow_redirects=True
                ).data.decode('utf-8')
            )
        db.session.delete(user)
        db.session.commit()

    def test_logout(self):
        with self.app as a:
            with self.app.session_transaction() as session:
                session['oauth_access_token'] = 'oauth_access_token'
                session['user_id'] = 'user_id'
            self.assertIsInstance(a.get('/logout'), flask.Response)
            self.assertNotIn('oauth_access_token', flask.session)
            self.assertNotIn('user_id', flask.session)

    def test_load_user_from_session(self):
        user = User(github_id=999, username='testuser')
        db.session.add(user)
        db.session.commit()

        with self.app as c:
            with c.session_transaction() as sess:
                sess['user_id'] = user.id
            c.get('/')
            self.assertEqual(flask.g.user.id, user.id)

    def test_repository_add_requires_auth(self):
        self.assertEqual(
            self.app.post('/repository', data={'full_name': 'org/repo'}).status_code, 403
        )

    @responses.activate
    def test_repository_add(self):
        user = User(github_id=1001, username='submitter')
        db.session.add(user)
        db.session.commit()
        prefix = 'a' * 30
        payload = {
            'id': 501,
            'name': 'awesome-tool',
            'full_name': 'org/awesome-tool',
            'html_url': 'https://github.com/org/awesome-tool',
            'description': 'An awesome tool',
            'homepage': 'https://example.com',
            'language': 'Python',
            'created_at': '2024-01-15T10:00:00Z',
            'stargazers_count': 250,
            'forks_count': 15,
            'open_issues_count': 3,
            'size': 512,
            'subscribers_count': 12,
            'fork': False,
            'archived': False,
            'disabled': False,
            'license': {'key': 'mit'},
            'topics': ['python', 'cli', prefix + '-first', prefix + '-second']
        }
        responses.add(
            responses.GET, 'https://api.github.com/repos/{}'.format(payload['full_name']),
            status=200, body=json.dumps(payload), content_type='application/json'
        )
        with self.app as client:
            with client.session_transaction() as sess:
                sess['user_id'] = user.id
            res = client.post(
                '/repository',
                data={'full_name': payload['html_url']},
                headers={'Referer': 'https://evil.example.com/phish'},
                follow_redirects=False
            )
            self.assertEqual(res.status_code, 302)
            self.assertEqual(res.headers['Location'], '/')
            res = client.get('/', follow_redirects=True)
            self.assertEqual(res.status_code, 200)
            self.assertIn('The repository has been successfully added', res.data.decode('utf-8'))
            added = db.session.get(Repo, payload['id'])
            self.assertIsNotNone(added)
            self.assertEqual(added.full_name, payload['full_name'])
            self.assertEqual(added.stargazers_count, payload['stargazers_count'])
            self.assertEqual(added.license, payload['license']['key'])
            self.assertTrue(added.mature)
            self.assertFalse(added.awesome)
            self.assertEqual({t.title for t in added.topics}, {'python', 'cli', prefix})
            self.assertIn(
                'The repository is already in the database',
                client.post(
                    '/repository', data={'full_name': payload['full_name']}, follow_redirects=True
                ).data.decode('utf-8')
            )
            self.assertIn(
                'The repository name or URL is not valid',
                client.post(
                    '/repository', data={'full_name': 'not-a-repo'}, follow_redirects=True
                ).data.decode('utf-8')
            )
        db.session.delete(added)
        db.session.delete(user)
        db.session.commit()

    @responses.activate
    def test_repository_add_rejects_ineligible(self):
        user = User(github_id=1002, username='validator')
        db.session.add(user)
        db.session.commit()
        forked = 'org/forked-repo'
        small = 'org/small-repo'
        responses.add(
            responses.GET, 'https://api.github.com/repos/{}'.format(forked),
            status=200,
            body=json.dumps({'id': 502, 'full_name': forked, 'fork': True}),
            content_type='application/json'
        )
        responses.add(
            responses.GET, 'https://api.github.com/repos/{}'.format(small),
            status=200,
            body=json.dumps({
                'id': 503, 'full_name': small, 'fork': False, 'stargazers_count': 10
            }),
            content_type='application/json'
        )
        with self.app as client:
            with client.session_transaction() as sess:
                sess['user_id'] = user.id
            self.assertIn(
                'Forked, archived, or disabled repositories are not supported',
                client.post(
                    '/repository', data={'full_name': forked}, follow_redirects=True
                ).data.decode('utf-8')
            )
            self.assertIn(
                'The repository must have at least',
                client.post(
                    '/repository', data={'full_name': small}, follow_redirects=True
                ).data.decode('utf-8')
            )
        db.session.delete(user)
        db.session.commit()
