from datetime import datetime
from unittest import TestCase, mock

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo, RepoTopics
from gitmostwanted.tasks.repo_metadata import metadata_erase, metadata_refresh


class TasksRepoMetadataTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    def test_erase_worthless_regardless_of_past_worth(self):
        self._repo(15, worth=-6, worth_max=10)  # e.g. deleted on GitHub after being "Solid"
        self._repo(16, worth=-5, worth_max=3)

        metadata_erase()

        db.session.expire_all()
        self.assertIsNone(db.session.get(Repo, 15))
        self.assertIsNotNone(db.session.get(Repo, 16))
        self._cleanup()

    def test_topic_diff_comparison(self):
        from gitmostwanted.models.repo import RepoTopics
        existing_topics = [RepoTopics(title='python'), RepoTopics(title='flask')]
        new_topics = {'python', 'flask'}
        diff = new_topics.difference(set(t.title for t in existing_topics))
        self.assertEqual(len(diff), 0)

        new_topics_with_extra = {'python', 'flask', 'sqlalchemy'}
        diff_extra = new_topics_with_extra.difference(set(t.title for t in existing_topics))
        self.assertEqual(diff_extra, {'sqlalchemy'})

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
            'description': 'd', 'forks_count': 1, 'full_name': repo.full_name, 'homepage': None,
            'language': 'Python', 'open_issues_count': 0, 'size': 1, 'stargazers_count': 1,
            'subscribers_count': 1, 'license': {'key': 'x' * 30}, 'topics': ['keep']
        }, 200

        metadata_refresh(14)

        db.session.expire_all()  # the task commits through its own session
        repo = db.session.get(Repo, 10)
        self.assertEqual({t.title for t in repo.topics}, {'keep'})
        self.assertEqual(repo.license, 'x' * 20)
        self.assertFalse(repo.awesome)
        self._cleanup()

    @mock.patch('gitmostwanted.tasks.repo_metadata.api.repo_info_by_id')
    def test_refresh_detects_awesome_list(self, fake):
        repo = self._repo(14)
        fake.return_value = {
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
