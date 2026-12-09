from datetime import date, datetime, timedelta
from itertools import chain
from types import GeneratorType
from unittest import TestCase, mock

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo
from gitmostwanted.models.repo import RepoMean, RepoStars
from gitmostwanted.tasks.repo_status import \
    last_known_mean, repo_mean, result_mean, result_normalize, result_split, status_detect, \
    status_refresh


class TasksRepoStatusTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        db.create_all()
        db.session.add(
            Repo(
                created_at=datetime.now(), description='test', full_name='test/test',
                html_url='http://py.test', id=1, name='test'
            )
        )
        db.session.commit()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    def test_normalize_result(self):
        result = result_normalize([[28, 28], [8, 8]], 28)
        self.assertIsInstance(result, GeneratorType)

        lst = list(result)
        self.assertEqual(lst[0], 8)
        self.assertEqual(lst[1], 0)
        self.assertEqual(lst[20], 28)
        self.assertEqual(len(lst), 28)

    def test_normalize_result_cross_year(self):
        d1 = (datetime(2020, 1, 1) + timedelta(days=364)).toordinal()  # Dec 30
        d2 = (datetime(2020, 1, 1) + timedelta(days=365)).toordinal()  # Dec 31
        d3 = (datetime(2021, 1, 1) + timedelta(days=0)).toordinal()    # Jan 1

        result = list(result_normalize([(d1, 10), (d2, 20), (d3, 30)], 3))
        self.assertEqual(result, [10, 20, 30])

    def test_split_result(self):
        result = result_split(list(range(28)), 7)
        self.assertIsInstance(result, GeneratorType)

        lst = list(result)
        self.assertEqual(len(lst), 4)
        self.assertEqual(len(lst[0]), 7)

    def test_find_last_known_mean(self):
        self.assertEqual(last_known_mean(1, 7), 7.0)
        db.session.add(RepoMean(repo_id=1, created_at=datetime.now(), value=77.0))
        db.session.commit()
        self.assertEqual(last_known_mean(1, 999), 77.0)

    def test_calculate_mean(self):
        def gn_normal():
            yield [10, 20]

        def gn_mixed():
            yield [10, 99999, 10]

        def gn_single():
            yield [42]

        def gn_empty():
            yield []

        def gn_none():
            return
            yield

        self.assertEqual(result_mean(gn_normal(), 1), 15)
        self.assertEqual(result_mean(gn_mixed(), 1), 1)
        self.assertEqual(result_mean(gn_mixed(), 10), 10)
        self.assertEqual(result_mean(chain(gn_mixed(), gn_normal()), 1), 8)
        self.assertEqual(result_mean(gn_single(), 5), 5)
        self.assertEqual(result_mean(gn_empty(), 5), 5)
        self.assertEqual(result_mean(gn_none(), 5), 5)

    def test_calculate_repo_mean(self):
        self.assertEqual(repo_mean([[0, 1], [1, 2], [2, 3], [3, 100]], 8, 2, 1000), 250.375)

    def test_status_detect_cross_year(self):
        db.session.add(
            Repo(
                created_at=datetime.now(), description='test2', full_name='test/test2',
                html_url='http://py.test/2', id=2, name='test2', status='unknown'
            )
        )
        # 14 days in 2020 (Dec 18 - Dec 31)
        for d in range(353, 367):
            db.session.add(RepoStars(repo_id=2, year=2020, day=d, stars=10))
        # 14 days in 2021 (Jan 1 - Jan 14)
        for d in range(1, 15):
            db.session.add(RepoStars(repo_id=2, year=2021, day=d, stars=10))
        db.session.commit()

        status_detect(28, 7)

        # all 28 days across the new year are read: 10 stars every day
        self.assertEqual(self._measured(2), 10)

    def test_status_detect_uses_latest_days(self):
        db.session.add(
            Repo(
                created_at=datetime.now(), description='test3', full_name='test/test3',
                html_url='http://py.test/3', id=3, name='test3', status='unknown'
            )
        )
        # 28 old days without activity followed by 28 recent active days
        for d in range(1, 57):
            db.session.add(RepoStars(repo_id=3, year=2021, day=d, stars=0 if d <= 28 else 10))
        db.session.commit()

        status_detect(28, 7)

        self.assertEqual(self._measured(3), 10)  # the inactive older days are not used

    def _measured(self, repo_id):
        return RepoMean.query.filter_by(repo_id=repo_id, created_at=date.today()).one().value

    def _repo_with_ranks(self, repo_id, worth, ranks):
        db.session.add(Repo(
            created_at=datetime.now(), full_name='test/w{}'.format(repo_id), name='w',
            html_url='http://py.test', id=repo_id, status='unknown', worth=worth
        ))
        db.session.add(RepoStars(repo_id=repo_id, year=2026, day=1, stars=1))
        for i, rank in enumerate(ranks):
            db.session.add(RepoMean(
                repo_id=repo_id, created_at=date(2024 + i // 12, 1 + i % 12, 1), value=1,
                percentile=rank
            ))
        db.session.commit()

    def _peers(self, values):
        # measurements of other repositories within the last 60 days
        for i, value in enumerate(values):
            repo_id = 500 + i
            db.session.add(Repo(
                created_at=datetime.now(), full_name='test/p{}'.format(repo_id), name='p',
                html_url='http://py.test', id=repo_id, status='promising'
            ))
            db.session.add(RepoMean(
                repo_id=repo_id, created_at=date.today() - timedelta(days=5), value=value
            ))
        db.session.commit()

    @mock.patch('gitmostwanted.tasks.repo_status.repo_mean')
    def test_status_detect_ranks_and_applies_worth_step(self, fake_mean):
        RepoMean.query.filter(RepoMean.created_at > date.today() - timedelta(days=60)).delete()
        db.session.commit()
        self._peers(range(1, 101))  # values 1..100
        self._repo_with_ranks(4, 10, [90] * 12)
        self._repo_with_ranks(5, 4, [50] * 12)
        self._repo_with_ranks(6, 7, [90] * 12)

        fake_mean.side_effect = lambda *args: {4: 25.5, 5: 52.5, 6: 0.05}[args[3]]
        last_known = mock.patch(
            'gitmostwanted.tasks.repo_status.last_known_mean', side_effect=lambda rid: rid
        )
        with last_known:
            status_detect(28, 7)

        db.session.expire_all()
        measured = {
            m.repo_id: m for m in RepoMean.query.filter(
                RepoMean.repo_id.in_((4, 5, 6)), RepoMean.created_at == date.today()
            )
        }
        result = {
            i: (db.session.get(Repo, i).worth, db.session.get(Repo, i).status) for i in (4, 5, 6)
        }
        # p25: 65 points below its 12-month median -> -1
        self.assertEqual(result[4], (9, 'promising'))
        self.assertAlmostEqual(measured[4].percentile, 25, delta=1)
        # holding its rank above p42 -> +1
        self.assertEqual(result[5], (5, 'promising'))
        # no signal -> unchanged, shown as hopeless, stored without a rank
        self.assertEqual(result[6], (7, 'hopeless'))
        self.assertIsNone(measured[6].percentile)

    def test_status_refresh_keeps_worth(self):
        cases = ((60, 'promising', 7), (61, 'hopeless', 5), (62, 'hopeless', -1))
        for repo_id, status, worth in cases:
            repo = Repo(
                created_at=datetime.now(), full_name='test/r{}'.format(repo_id), name='r',
                html_url='http://py.test', id=repo_id, status=status, worth=worth
            )
            repo.status_updated_at = datetime.now() - timedelta(days=30)
            db.session.add(repo)
        db.session.commit()

        status_refresh(28)

        db.session.expire_all()
        self.assertEqual(
            [(r.worth, r.status) for r in (db.session.get(Repo, i) for i in (60, 61, 62))],
            [(7, 'new'), (5, 'new'), (-1, 'deleted')]
        )
