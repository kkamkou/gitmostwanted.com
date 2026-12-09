"""
Recompute the "worth" of repositories from their stored ranks, with the rule of lib/worth.py.

Only a preview unless --apply is given. Deleted repositories are skipped and the maturity is
never touched. Not needed for the rule to work: the worth already follows it going forward.

Usage: python scripts/repository_worth_reset.py [--apply] [repository_id]
"""
import argparse
from collections import Counter
from itertools import groupby

from gitmostwanted.app import app, db, log
from gitmostwanted.lib.worth import worth_step
from gitmostwanted.models.repo import Repo, RepoMean


def recompute(repo_id: int = None, apply: bool = False) -> dict:
    start, maximum = app.config['REPOSITORY_WORTH_DEFAULT'], app.config['REPOSITORY_WORTH_MAX']

    ranks = db.select(RepoMean.repo_id, RepoMean.percentile)\
        .join(Repo, Repo.id == RepoMean.repo_id)\
        .where(Repo.status != 'deleted')\
        .order_by(RepoMean.repo_id, RepoMean.created_at)
    current = db.select(Repo.id, Repo.worth).where(Repo.status != 'deleted')
    if repo_id is not None:
        ranks = ranks.where(RepoMean.repo_id == repo_id)
        current = current.where(Repo.id == repo_id)

    computed = {}
    for rid, rows in groupby(db.session.execute(ranks).all(), key=lambda row: row[0]):
        history, worth = [], start
        for _, rank in rows:
            history.append(rank)
            worth = min(maximum, worth + worth_step(history))
        computed[rid] = worth

    before = dict(db.session.execute(current).all())
    changed = {rid: w for rid, w in computed.items() if rid in before and before[rid] != w}

    if apply:
        for rid, worth in changed.items():
            db.session.query(Repo).filter(Repo.id == rid).update({Repo.worth: worth})
        db.session.commit()

    solid = app.config['REPOSITORY_WORTH_SOLID']
    after = {**before, **changed}
    return {
        'applied': apply,
        'repositories': len(before),
        'changed': len(changed),
        'solid_before': sum(1 for w in before.values() if w >= solid),
        'solid_after': sum(1 for w in after.values() if w >= solid),
        'retired_after': sum(1 for w in after.values() if w <= -1),
        'worth_after': dict(sorted(Counter(after.values()).items())),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('repository_id', nargs='?', type=int)
    parser.add_argument(
        '--apply', action='store_true', help='write the changes (preview otherwise)'
    )
    args = parser.parse_args()

    with app.app_context():
        summary = recompute(args.repository_id, args.apply)
    log.info('Worth reset: %s', summary)
    print(summary)
