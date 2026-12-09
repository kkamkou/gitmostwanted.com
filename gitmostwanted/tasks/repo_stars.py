from datetime import datetime, timedelta

from gitmostwanted.app import app, db, celery
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.models.repo import Repo, RepoStars
from gitmostwanted.services import bigquery


@celery.task()
def stars_mature(num_days, num_repos=57):
    service = bigquery.instance(app)

    jobs = []

    # mature repos come first, the rest of the budget is spent to make new ones mature
    repos = Repo.query\
        .filter(Repo.status == 'new')\
        .filter(
            Repo.mature.is_(True) |
            (Repo.stargazers_count >= app.config['REPOSITORY_STARS_MIN'])
        )\
        .order_by(Repo.mature.desc(), Repo.checked_at.asc())\
        .limit(num_repos)  # donations will increase this number
    for repo in repos:
        query = queries.stars_by_repo_daily(
            repo_id=repo.id, date_from=datetime.now() + timedelta(days=num_days * -1),
            date_to=datetime.now()
        )

        job = Job(service, query, batch=True)
        job.execute()

        jobs.append((job, repo))

    for job in jobs:
        for row in results_of(job[0]):
            db.session.add(RepoStars(repo_id=job[1].id, stars=row[0], year=row[1], day=row[2]))

        status_old = job[1].status
        job[1].status = 'unknown'

        db.session.commit()

        app.logger.info(
            'Repository {0} got a new status {1} (was: {2})'
            .format(job[1].id, job[1].status, status_old)
        )
