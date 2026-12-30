from celery.schedules import crontab


timezone = 'Europe/Berlin'

include = (
    'gitmostwanted.tasks.repo_most_starred', 'gitmostwanted.tasks.repo_stars',
    'gitmostwanted.tasks.repo_metadata', 'gitmostwanted.tasks.repo_status',
    'gitmostwanted.tasks.github'
)

# celery beat
beat_schedule = {
    'metadata-refresh': {
        'task': 'gitmostwanted.tasks.repo_metadata.metadata_refresh',
        'schedule': crontab(minute=30, hour=0),
        'args': [14]
    },
    'metadata-erase': {
        'task': 'gitmostwanted.tasks.repo_metadata.metadata_erase',
        'schedule': crontab(minute=50, hour=0)
    },
    'metadata-maturity': {
        'task': 'gitmostwanted.tasks.repo_metadata.metadata_maturity',
        'schedule': crontab(minute=30, hour=1),
        'args': [3]
    },
    'most-starred-week': {
        'task': 'gitmostwanted.tasks.repo_most_starred.most_starred_week',
        'schedule': crontab(minute=0, hour=9, day_of_week=1)
    },
    'most-starred-month': {
        'task': 'gitmostwanted.tasks.repo_most_starred.most_starred_month',
        'schedule': crontab(minute=0, hour=10, day_of_month=1)
    },
    # BigQuery bills the scanned days: the long spans are rolling, so all months cost about the
    # same, and none of them runs together with another report
    'most-starred-quarter': {
        'task': 'gitmostwanted.tasks.repo_most_starred.most_starred_quarter',
        'schedule': crontab(minute=0, hour=11, day_of_week=1)
    },
    'most-starred-year': {
        'task': 'gitmostwanted.tasks.repo_most_starred.most_starred_year',
        'schedule': crontab(minute=0, hour=10, day_of_month=2)
    },
    'status-refresh': {
        'task': 'gitmostwanted.tasks.repo_status.status_refresh',
        'schedule': crontab(minute=0, hour=3),
        'args': [28]
    },
    'status-detect': {
        'task': 'gitmostwanted.tasks.repo_status.status_detect',
        'schedule': crontab(minute=30, hour=4),
        'args': [28, 7]  # num_days, chunk_size (weekly chunks)
    },
    # one 28-day BigQuery scan for all picked repositories, their number does not change the costs:
    # 500 a day are 14000 in 28 days, as many as metadata-refresh keeps up to date
    'stars-mature': {
        'task': 'gitmostwanted.tasks.repo_stars.stars_mature',
        'schedule': crontab(minute=30, hour=3),
        'args': [28, 500]  # num_days, num_repos
    }
}
