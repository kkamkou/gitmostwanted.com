import importlib.util
from datetime import date, datetime
from unittest import TestCase

from gitmostwanted.app import db
from gitmostwanted.models.repo import Repo, RepoMean


def script():
    spec = importlib.util.spec_from_file_location(
        'repository_worth_reset', 'scripts/repository_worth_reset.py'
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ScriptWorthResetTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        db.create_all()

    @classmethod
    def tearDownClass(cls):
        db.drop_all()

    def test_recompute(self):
        histories = {
            31: (10, [100] * 10 + [100 * 0.9 ** i for i in range(1, 7)]),  # inflated: 10 -> 5
            32: (4, [100, 100, 100]),                                       # earned: 4 -> 6
            33: (10, [100] * 12),                                           # correct already
        }
        for repo_id, (worth, values) in histories.items():
            db.session.add(Repo(
                id=repo_id, name='r', full_name='o/r{}'.format(repo_id), html_url='https://x',
                created_at=datetime.now(), worth=worth, mature=True
            ))
            for i, value in enumerate(values):
                db.session.add(RepoMean(
                    repo_id=repo_id, value=value, created_at=date(2024 + i // 12, 1 + i % 12, 1)
                ))
        db.session.add(Repo(  # no history: left alone
            id=34, name='r', full_name='o/r34', html_url='https://x', created_at=datetime.now(),
            worth=7, mature=True
        ))
        db.session.commit()
        reset = script()

        summary = reset.recompute(dry_run=True)
        db.session.expire_all()
        self.assertEqual((summary['repositories'], summary['changed']), (4, 2))
        # 31 leaves "Solid" (10 -> 5), 32 joins it (4 -> 6)
        self.assertEqual((summary['solid_before'], summary['solid_after']), (3, 3))
        self.assertEqual(db.session.get(Repo, 31).worth, 10)  # dry run changes nothing

        self.assertEqual(reset.recompute(repo_id=32)['changed'], 1)
        db.session.expire_all()
        self.assertEqual([db.session.get(Repo, i).worth for i in (31, 32)], [10, 6])

        reset.recompute()
        db.session.expire_all()
        self.assertEqual(
            [(r.worth, r.mature) for r in (db.session.get(Repo, i) for i in (31, 32, 33, 34))],
            [(5, True), (6, True), (10, True), (7, True)]
        )
