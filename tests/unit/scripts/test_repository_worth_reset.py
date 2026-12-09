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

    def test_preview_apply_and_skip_deleted(self):
        for repo_id, worth, status, ranks in (
            (31, 10, 'new', [90] * 4 + [30] * 3),    # declined: 3 + 4 - 3 = 4
            (32, 2, 'hopeless', [60] * 4),           # steady: 3 + 4 = 7
            (33, 8, 'deleted', [90] * 12),           # retired: never touched
            (34, 6, 'new', [None] * 5),              # no signal: stays at the start value
        ):
            db.session.add(Repo(
                id=repo_id, name='r', full_name='o/r{}'.format(repo_id), html_url='https://x',
                created_at=datetime.now(), worth=worth, mature=False, status=status
            ))
            for i, rank in enumerate(ranks):
                db.session.add(RepoMean(
                    repo_id=repo_id, value=1, percentile=rank, created_at=date(2025, 1 + i, 1)
                ))
        db.session.commit()
        reset = script()

        preview = reset.recompute()
        db.session.expire_all()
        self.assertEqual((preview['applied'], preview['repositories'], preview['changed']),
                         (False, 3, 3))
        self.assertEqual(db.session.get(Repo, 31).worth, 10)  # nothing written

        reset.recompute(apply=True)
        db.session.expire_all()
        self.assertEqual(
            [(r.worth, r.mature) for r in (db.session.get(Repo, i) for i in (31, 32, 33, 34))],
            [(4, False), (7, False), (8, False), (3, False)]
        )
