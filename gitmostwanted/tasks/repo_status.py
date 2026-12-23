from bisect import insort
from datetime import date, datetime, timedelta
from statistics import variance, mean
from types import GeneratorType

from sqlalchemy.sql import expression

from gitmostwanted.app import db, celery, log
from gitmostwanted.lib.worth import PEERS_DAYS, SIGNAL_FLOOR, is_hopeless, percentile, worth_step
from gitmostwanted.models.repo import Repo, RepoStars, RepoMean


@celery.task()
def status_detect(num_days, chunk_size):
    peers = peers_of(date.today())
    repos = Repo.query.filter(Repo.status == 'unknown')
    for repo in repos:
        result = db.session.query(RepoStars.year, RepoStars.day, RepoStars.stars)\
            .filter(RepoStars.repo_id == repo.id)\
            .order_by(expression.desc(RepoStars.year), expression.desc(RepoStars.day))\
            .limit(num_days)\
            .all()

        if result:
            result = [
                ((datetime(y, 1, 1) + timedelta(days=d - 1)).toordinal(), s)
                for y, d, s in result
            ]

        val = 0 if not result else repo_mean(
            result, num_days, chunk_size, last_known_mean(repo.id)
        )
        rank = percentile(val, peers)
        if rank is not None:
            insort(peers, val)

        ranks = [p for (p,) in db.session.query(RepoMean.percentile)
                 .filter(RepoMean.repo_id == repo.id, RepoMean.created_at < date.today())
                 .order_by(RepoMean.created_at)]
        step = worth_step(ranks + [rank])

        status_old, worth_old = repo.status, repo.worth
        repo.status = 'hopeless' if is_hopeless(rank) else 'promising'
        repo.worth = repo.worth + step

        log.info(
            'Repository status of {0}({1}) has been changed to {2} (was: {3}), val: {4}, '
            'percentile: {5}, worth: {6} (was: {7})'
            .format(
                repo.id, repo.full_name, repo.status, status_old, val, rank, repo.worth, worth_old
            )
        )

        db.session.merge(
            RepoMean(repo_id=repo.id, value=val, percentile=rank, created_at=date.today())
        )
        db.session.commit()


@celery.task()
def status_refresh(num_days):
    repos = Repo.query\
        .filter(Repo.status.in_(('promising', 'hopeless')))\
        .filter(
            Repo.status_updated_at.is_(None) |
            (Repo.status_updated_at <= datetime.now() + timedelta(days=num_days * -1))
        )
    for repo in repos:
        RepoStars.query.filter(RepoStars.repo_id == repo.id).delete()

        # the worth is changed in status_detect, together with the new measurement
        repo.status = 'new' if repo.worth > -1 else 'deleted'

        db.session.commit()


def peers_of(day: date) -> list:
    """Sorted values with signal measured within PEERS_DAYS up to `day`."""
    return sorted(
        v for (v,) in db.session.query(RepoMean.value)
        .filter(RepoMean.created_at > day - timedelta(days=PEERS_DAYS))
        .filter(RepoMean.created_at <= day)
        .filter(RepoMean.value >= SIGNAL_FLOOR)
    )


def last_known_mean(repo_id: int, default: float = 0.0):
    last_mean = db.session.query(RepoMean.value) \
        .filter(RepoMean.repo_id == repo_id) \
        .order_by(expression.desc(RepoMean.created_at)) \
        .first()
    return default if not last_mean else last_mean.value


def repo_mean(lst: list, lst_size: int, chunk_size: int, default_gap_val: float):
    return result_mean(
        result_split(list(result_normalize(lst, lst_size)), chunk_size),
        default_gap_val
    )


def result_mean(chunks: GeneratorType, normalized_val: float):
    means = []
    for chunk in chunks:
        if not chunk:
            continue
        if len(chunk) < 2 or variance(chunk) >= 1000:
            means.append(normalized_val)
        else:
            means.append(mean(chunk))
    return mean(means) if means else normalized_val


def result_normalize(lst: list, lst_size: int):
    fst = sorted(lst)[0][0]
    lst = dict(lst)
    for i in range(lst_size):
        key = fst + i
        yield 0 if key not in lst else lst[key]


def result_split(lst: list, chunk_size: int):
    for i in range(len(lst) // chunk_size):
        yield lst[(i * chunk_size):((i + 1) * chunk_size)]
