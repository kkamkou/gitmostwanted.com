from datetime import date, timedelta

from gitmostwanted.app import app, db, celery
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.models.repo import Repo, RepoStars
from gitmostwanted.services import bigquery


@celery.task()
def stars_mature(num_days, num_repos=500):
    # mature repos come first, the rest of the budget is spent to make new ones mature
    repos = Repo.query\
        .filter(Repo.status == 'new')\
        .filter(
            Repo.mature.is_(True) |
            (Repo.stargazers_count >= app.config['REPOSITORY_STARS_MIN'])
        )\
        .order_by(Repo.mature.desc(), Repo.checked_at.asc())\
        .limit(num_repos)\
        .all()
    if not repos:
        return

    ids = [repo.id for repo in repos]
    query = queries.stars_by_repo_daily(
        ids, date_from=date.today() - timedelta(days=num_days),
        date_to=date.today() - timedelta(days=1)  # today is not complete yet
    )
    db.session.commit()  # no open transaction while waiting for BigQuery

    job = Job(bigquery.instance(app), query, batch=True)
    job.execute()
    rows = list(results_of(job))

    RepoStars.query.filter(RepoStars.repo_id.in_(ids)).delete()
    for repo_id, stars, year, day in rows:
        db.session.add(RepoStars(repo_id=int(repo_id), stars=stars, year=year, day=day))
    for repo in repos:
        repo.status = 'unknown'
    db.session.commit()

    app.logger.info('%s repositories got %s days of activity', len(ids), len(rows))
