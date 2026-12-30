from datetime import datetime

import arrow
from sqlalchemy.exc import DataError

from gitmostwanted.app import app, db, celery
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.lib.github.api import repo_info_by_id
from gitmostwanted.models import report
from gitmostwanted.models.repo import Repo
from gitmostwanted.services import bigquery


def most_starred_by_span(model_name: str, span_name: str, anchor: arrow.Arrow):
    rng = anchor.span(span_name)
    most_starred_sync(model_name, queries.most_starred_range(rng[0], rng[1]))


def previous_span(span_name: str) -> arrow.Arrow:
    # the last day of the previous span, so the task can run on any day of the current one
    return arrow.utcnow().floor(span_name).shift(days=-1)


@celery.task()
def most_starred_week():
    most_starred_by_span('ReportAllWeekly', 'week', previous_span('week'))


@celery.task()
def most_starred_month():
    most_starred_by_span('ReportAllMonthly', 'month', previous_span('month'))


@celery.task()
def most_starred_quarter():
    today = arrow.utcnow().floor('day')
    most_starred_sync(
        'ReportAllQuarterly',
        queries.most_starred_range(today.shift(days=-90), today.shift(days=-1))
    )


@celery.task()
def most_starred_year():
    # complete months only: a month of one day would weigh as much as a whole one
    month = arrow.utcnow().floor('month')
    most_starred_sync(
        'ReportAllYearly',
        queries.most_starred_monthly(month.shift(months=-12), month.shift(days=-1))
    )


def most_starred_sync(model_name: str, query: str):
    app.logger.info('Importing repos of %s (query: %s)', model_name, query)

    model = getattr(report, model_name)
    job = Job(bigquery.instance(app), query)
    job.execute()

    rows = []
    for repo_id, cnt in results_of(job):
        info, code = repo_info_by_id(repo_id)
        if code in (401, 429):
            raise RuntimeError('GitHub API is not accessible (code={})'.format(code))
        if info:
            rows.append((info, cnt))
    if not rows:
        raise RuntimeError('Nothing to import, the former {} is kept'.format(model_name))

    db.session.query(model).delete()

    for info, cnt in rows:
        try:
            with db.session.begin_nested():
                import_repo(model, info, cnt)
        except DataError as e:
            app.logger.error('Repository %s cannot be imported: %s', info['full_name'], e.orig)

    db.session.commit()


def import_repo(model, info: dict, cnt: int):
    entry = db.session.merge(
        model(
            id=info['id'],
            cnt_watch=cnt,
            repo=Repo(
                id=info['id'],
                created_at=datetime.strptime(info['created_at'], '%Y-%m-%dT%H:%M:%SZ'),
                description=info['description'],
                full_name=info['full_name'],
                homepage=info['homepage'],
                html_url=info['html_url'],
                language=info['language'],
                name=info['name']
            )
        )
    )
    if entry.repo.status == 'deleted':  # retired before, but active again
        entry.repo.status = 'new'
        entry.repo.worth = app.config['REPOSITORY_WORTH_DEFAULT']

    app.logger.info(
        'Repository %s(%s) has a new activity score %s', info['id'], info['full_name'], cnt
    )
