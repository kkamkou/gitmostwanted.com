from datetime import datetime

import arrow

from gitmostwanted.app import app, db, celery
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.lib.github.api import repo_info_by_id
from gitmostwanted.models import report
from gitmostwanted.models.repo import Repo
from gitmostwanted.services import bigquery


@celery.task()
def most_starred_day():
    most_starred_sync('ReportAllDaily', queries.most_starred_day(arrow.utcnow().shift(days=-1)))


def most_starred_by_span(model_name: str, span_name: str, anchor: arrow.Arrow = None):
    rng = (anchor or arrow.utcnow().shift(days=-1)).span(span_name)
    most_starred_sync(model_name, queries.most_starred_range(rng[0], rng[1]))


def previous_span(span_name: str) -> arrow.Arrow:
    # the last day of the previous span, so the task can run on any day of the current one
    return arrow.utcnow().floor(span_name).shift(days=-1)


@celery.task()
def most_starred_week():
    most_starred_by_span('ReportAllWeekly', 'week')


@celery.task()
def most_starred_month():
    most_starred_by_span('ReportAllMonthly', 'month', previous_span('month'))


@celery.task()
def most_starred_quarter():
    most_starred_by_span('ReportAllQuarterly', 'quarter', previous_span('quarter'))


@celery.task()
def most_starred_year():
    most_starred_by_span('ReportAllYearly', 'year', previous_span('year'))


def most_starred_sync(model_name: str, query: str):
    app.logger.info('Importing repos of %s (query: %s)', model_name, query)

    model = getattr(report, model_name)
    service = bigquery.instance(app)

    db.session.query(model).delete()

    job = Job(service, query)
    job.execute()

    for row in results_of(job):
        info, code = repo_info_by_id(row[0])
        if not info:
            continue

        db.session.merge(
            model(
                id=row[0],
                cnt_watch=row[2],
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

        app.logger.info(
            'Repository {0}({1}) has a new number of watchers {2}'
            .format(row[0], info['full_name'], row[2])
        )

    db.session.commit()
