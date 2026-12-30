from datetime import date, datetime, timedelta
from unittest import TestCase, mock

from sqlalchemy.exc import DataError

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo, RepoMean, RepoTopics
from gitmostwanted.tasks.repo_metadata import \
    metadata_erase, metadata_maturity, metadata_refresh


class TasksRepoMetadataTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    def test_erase_worthless(self):
        self._repo(15, worth=-6)
        self._repo(16, worth=-5)

        metadata_erase()

        db.session.expire_all()
        self.assertIsNone(db.session.get(Repo, 15))
        self.assertIsNotNone(db.session.get(Repo, 16))
        self._cleanup()

    def test_maturity(self):
        for repo_id, checks in ((17, 3), (18, 2)):
            self._repo(repo_id)
            for i in range(checks):
                db.session.add(RepoMean(
                    repo_id=repo_id, value=1, created_at=date.today() - timedelta(days=30 * i)
                ))
        db.session.commit()

        self.assertEqual(metadata_maturity(3), 1)

        db.session.expire_all()
        self.assertTrue(db.session.get(Repo, 17).mature)
        self.assertFalse(db.session.get(Repo, 18).mature)
        RepoMean.query.delete()
        self._cleanup()

    def _repo(self, repo_id, **kwargs):
        repo = Repo(
            id=repo_id, full_name='org/r{}'.format(repo_id), name='r{}'.format(repo_id),
            html_url='https://example.com', created_at=datetime.now(), **kwargs
        )
        db.session.add(repo)
        db.session.commit()
        return repo

    def _cleanup(self):
        Repo.query.delete()
        db.session.commit()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_syncs_topics_and_license(self, fake):
        repo = self._repo(10, topics=[RepoTopics(title='old'), RepoTopics(title='keep')])
        fake.return_value = {
            'name': 'new', 'html_url': 'https://github.com/org/new',  # renamed
            'description': 'd', 'forks_count': 1, 'full_name': 'org/new', 'homepage': None,
            'language': 'Python', 'open_issues_count': 0, 'size': 1, 'stargazers_count': 1,
            'subscribers_count': 1, 'license': {'key': 'x' * 30}, 'topics': ['keep']
        }, 200

        metadata_refresh(14)

        db.session.expire_all()  # the task commits through its own session
        repo = db.session.get(Repo, 10)
        self.assertEqual({t.title for t in repo.topics}, {'keep'})
        self.assertEqual(repo.license, 'x' * 20)
        self.assertEqual(
            (repo.name, repo.full_name, repo.html_url),
            ('new', 'org/new', 'https://github.com/org/new')
        )
        self.assertFalse(repo.awesome)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_detects_awesome_list(self, fake):
        repo = self._repo(14)
        fake.return_value = {
            'name': repo.name, 'html_url': repo.html_url,
            'description': None, 'forks_count': 1, 'full_name': repo.full_name, 'homepage': None,
            'language': 'Go', 'open_issues_count': 0, 'size': 1, 'stargazers_count': 1,
            'subscribers_count': 1, 'license': None, 'topics': ['awesome', 'awesome-list']
        }, 200

        metadata_refresh(14)

        db.session.expire_all()
        self.assertTrue(db.session.get(Repo, 14).awesome)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_does_not_penalize_rate_limit(self, fake):
        self._repo(11, worth=5)
        self._repo(12, worth=5)
        fake.return_value = None, 429

        metadata_refresh(14)

        db.session.expire_all()
        self.assertEqual(fake.call_count, 1)
        self.assertEqual(db.session.get(Repo, 11).worth, 5)
        self.assertEqual(db.session.get(Repo, 12).worth, 5)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_penalizes_missing_repo(self, fake):
        self._repo(13, worth=5)
        fake.return_value = None, 404

        metadata_refresh(14)

        db.session.expire_all()
        self.assertEqual(db.session.get(Repo, 13).worth, 4)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_penalizes_only_missing_repo(self, fake):
        self._repo(17, worth=5)
        for code in (0, 403, 500):
            fake.return_value = None, code
            metadata_refresh(14)
            db.session.expire_all()
            self.assertEqual(db.session.get(Repo, 17).worth, 5, code)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.repo_update')
    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_continues_after_broken_repo(self, fake, fake_update):
        self._repo(18)
        self._repo(19)
        fake.return_value = {'id': 1}, 200
        fake_update.side_effect = [DataError('', {}, Exception('too long')), None]

        metadata_refresh(14)

        self.assertEqual(fake_update.call_count, 2)
        self._cleanup()
