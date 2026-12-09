"""
Recompute the "worth" of repositories from their monthly means, with the rule of lib/worth.py.

Usage: python scripts/repository_worth_reset.py [--dry-run] [repository_id]
"""
import argparse
from collections import Counter
from itertools import groupby

from gitmostwanted.app import app, db, log
from gitmostwanted.lib.worth import worth_from_history
from gitmostwanted.models.repo import Repo, RepoMean


def recompute(repo_id: int = None, dry_run: bool = False) -> dict:
    start, maximum = app.config['REPOSITORY_WORTH_DEFAULT'], app.config['REPOSITORY_WORTH_MAX']

    means = db.select(RepoMean.repo_id, RepoMean.value)\
        .order_by(RepoMean.repo_id, RepoMean.created_at)
    current = db.select(Repo.id, Repo.worth)
    if repo_id is not None:
        means = means.where(RepoMean.repo_id == repo_id)
        current = current.where(Repo.id == repo_id)

    computed = {}
    rows = db.session.execute(means.execution_options(yield_per=10000))
    for rid, values in groupby(rows, key=lambda row: row[0]):
        computed[rid] = worth_from_history([v for _, v in values], start, maximum)

    before = dict(db.session.execute(current).all())
    changed = {rid: w for rid, w in computed.items() if rid in before and before[rid] != w}

    if not dry_run:
        for i, (rid, worth) in enumerate(changed.items(), 1):
            db.session.query(Repo).filter(Repo.id == rid).update({Repo.worth: worth})
            if i % 500 == 0:
                db.session.commit()
        db.session.commit()

    solid = app.config['REPOSITORY_WORTH_SOLID']
    after = {**before, **changed}
    return {
        'repositories': len(before),
        'changed': len(changed),
        'solid_before': sum(1 for w in before.values() if w >= solid),
        'solid_after': sum(1 for w in after.values() if w >= solid),
        'worth_after': dict(sorted(Counter(after.values()).items())),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('repository_id', nargs='?', type=int)
    parser.add_argument('--dry-run', action='store_true', help='report only, change nothing')
    args = parser.parse_args()

    with app.app_context():
        summary = recompute(args.repository_id, args.dry_run)
    log.info('Worth reset%s: %s', ' (dry run)' if args.dry_run else '', summary)
    print(summary)
