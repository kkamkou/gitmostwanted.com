import json
from datetime import datetime
from unittest import TestCase, mock

import sentry_sdk

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo
from gitmostwanted.models.user import User, UserAttitude
from gitmostwanted.services import sentry
from gitmostwanted.tasks.github import repo_starred_star, token_encrypt


class TasksGithubTestCase(TestCase):
    def setUp(self):
        db.create_all()

    def tearDown(self):
        db.session.rollback()
        db.drop_all()

    @mock.patch('gitmostwanted.tasks.github.user_starred')
    def test_star_repository_with_invalid_starred(self, fake):
        fake.return_value = None, 404
        self.assertFalse(repo_starred_star(1, token_encrypt('token')))
        fake.assert_called_once_with('token')

    @mock.patch('gitmostwanted.tasks.github.user_starred_star')
    @mock.patch('gitmostwanted.tasks.github.user_starred')
    def test_star_repository(self, fk_starred, fk_starred_star):
        db.session.add(User(id=1, github_id=1, username='u'))
        for repo_id in (1, 2, 3):
            db.session.add(Repo(
                id=repo_id, full_name='o/r{}'.format(repo_id), name='r', html_url='https://x',
                created_at=datetime.now()
            ))
        db.session.add_all([UserAttitude.like(1, 2), UserAttitude.like(1, 3)])
        db.session.commit()
        # 1 is starred only on GitHub, 2 is liked only here, 3 is in both under a new name,
        # 4 is unknown here
        fk_starred.return_value = [
            {'id': 1, 'full_name': 'o/r1'}, {'id': 3, 'full_name': 'new/name'},
            {'id': 4, 'full_name': 'o/r4'}
        ], 200

        self.assertEqual(repo_starred_star(1, token_encrypt('token')), (1, 1))

        fk_starred_star.assert_called_once_with('o/r2', 'token')
        self.assertEqual({a.repo_id for a in UserAttitude.list_liked_by_user(1)}, {1, 2, 3})

    @mock.patch('gitmostwanted.lib.github.api.requests.get', side_effect=RuntimeError('boom'))
    def test_token_is_not_reported_to_sentry(self, _):
        events = []
        sentry.register(mock.MagicMock(config={
            'ENVIRONMENT': 'testing', 'DEBUG': False, 'SENTRY_IO': {'flask': {
                'dsn': 'https://key@example.invalid/1',
                'configuration': {'before_send': lambda event, hint: events.append(event)}
            }}
        }))
        try:
            repo_starred_star.apply(args=(1, token_encrypt('gho_secret')))
        finally:
            sentry_sdk.init()
        self.assertEqual(len(events), 1)
        self.assertNotIn('gho_secret', json.dumps(events, default=str))
