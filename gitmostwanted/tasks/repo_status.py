from datetime import date, datetime, timedelta
from statistics import variance, mean
from types import GeneratorType

from sqlalchemy.sql import expression

from gitmostwanted.app import db, celery, log
from gitmostwanted.lib.worth import worth_step
from gitmostwanted.models.repo import Repo, RepoStars, RepoMean


@celery.task()
def status_detect(num_days, chunk_size):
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

        status_old = repo.status
        repo.status = 'hopeless' if val < 1 else 'promising'

        previous = [m.value for m in reversed(
            RepoMean.query
            .filter(RepoMean.repo_id == repo.id, RepoMean.created_at < date.today())
            .order_by(expression.desc(RepoMean.created_at))
            .limit(3)
            .all()
        )]
        worth_old = repo.worth
        repo.worth = repo.worth + worth_step(val, previous)

        log.info(
            'Repository status of {0}({1}) has been changed to {2} (was: {3}), val: {4}, '
            'worth: {5} (was: {6})'
            .format(repo.id, repo.full_name, repo.status, status_old, val, repo.worth, worth_old)
        )

        db.session.merge(RepoMean(repo=repo, value=val, created_at=date.today()))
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

        # the worth is changed in status_detect, together with the new mean value
        repo.status = 'new' if repo.worth > -1 else 'deleted'

        db.session.commit()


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
