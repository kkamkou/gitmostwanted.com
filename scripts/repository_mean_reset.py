from datetime import datetime

from gitmostwanted.app import app, db
from gitmostwanted.lib.bigquery import queries
from gitmostwanted.lib.bigquery.job import Job, results_of
from gitmostwanted.models.repo import Repo, RepoMean, RepoStars
from gitmostwanted.services import bigquery
from gitmostwanted.lib.worth import percentile
from gitmostwanted.tasks.repo_status import last_known_mean, peers_of, repo_mean


now = datetime.now()
service = bigquery.instance(app)
results = Repo.query\
    .filter(Repo.last_reset_at.is_(None))\
    .filter(Repo.stargazers_count > 1000)\
    .order_by(Repo.stargazers_count.desc())\
    .yield_per(10)\
    .all()
for result in results:
    if now.month == 1:
        date_from = datetime(year=now.year - 1, month=1, day=1)
        date_to = datetime(year=now.year - 1, month=12, day=1)
    else:
        date_from = datetime(year=now.year, month=1, day=1)
        date_to = datetime(year=now.year, month=now.month - 1, day=1)

    query = queries.stars_by_repo_monthly(
        repo_id=result.id, date_from=date_from, date_to=date_to
    )

    job = Job(service, query)
    job.execute()

    cnt = 0
    lst = {}
    for row in results_of(job):
        key = '{} {}'.format(row[1], row[3])
        lst[key] = lst.get(key, ()) + ((int(row[2]), int(row[0])),)

        db.session.merge(RepoStars(repo_id=result.id, stars=row[0], year=row[1], day=row[2]))
        cnt += 1

    db.session.query(RepoMean).filter(RepoMean.repo_id == result.id).delete()
    db.session.commit()

    for key in lst.keys():
        avg = repo_mean(lst[key], 28, 7, last_known_mean(result.id))
        created_at = datetime.strptime(key, '%Y %m').date()
        db.session.add(RepoMean(
            repo_id=result.id, created_at=created_at, value=avg,
            percentile=percentile(avg, peers_of(created_at))
        ))
        db.session.commit()

    db.session.query(Repo).filter(Repo.id == result.id)\
        .update({Repo.status: 'unknown', Repo.last_reset_at: now})
    db.session.commit()

    app.logger.info('Repository %d has %d days', result.id, cnt)
