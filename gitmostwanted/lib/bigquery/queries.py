from datetime import date

# Daily activity score of a repository, based on the GH Archive events
SCORE = """
    CAST(
        ROUND(
            SQRT(
                (
                    COUNTIF(type = 'ForkEvent') * 3 +
                    COUNTIF(type IN ('IssuesEvent', 'DiscussionEvent')) * 2 +
                    COUNTIF(type IN ('WatchEvent', 'IssueCommentEvent')) + 1
                ) * (
                    COUNTIF(type IN ('ReleaseEvent', 'PublicEvent')) * 5 +
                    COUNTIF(type IN (
                        'PullRequestEvent', 'PullRequestReviewEvent', 'MemberEvent'
                    )) * 3 +
                    COUNTIF(type = 'GollumEvent') * 2 +
                    COUNTIF(type IN (
                        'PushEvent', 'CreateEvent', 'DeleteEvent',
                        'PullRequestReviewCommentEvent', 'CommitCommentEvent'
                    )) + 1
                )
            ) - 1
        ) AS INT64
    )
"""

_MOST_STARRED = """
    SELECT repo.id, {score} AS cnt
    FROM `githubarchive.day.2*`
    WHERE _TABLE_SUFFIX BETWEEN '{date_from}' AND '{date_to}'
    GROUP BY repo.id
    ORDER BY cnt DESC
    LIMIT 50
"""

# GH Archive misses a different share of events every month, a raw sum ranks the intact months only.
# So a month brings up to 100 points: the 10th best score, as the best one can be a runaway bot.
# Repositories out of the best 1000 of a month get nothing for it
_MOST_STARRED_MONTHLY = """
    SELECT
        top.repo_id,
        CAST(ROUND(SUM(
            100 * LEAST(SAFE_DIVIDE(top.score, ranking[SAFE_ORDINAL(10)].score), 1)
        )) AS INT64) AS cnt
    FROM (
        SELECT ARRAY_AGG(STRUCT(repo_id, score) ORDER BY score DESC LIMIT 1000) AS ranking
        FROM (
            SELECT repo.id AS repo_id, SUBSTR(_TABLE_SUFFIX, 1, 5) AS month, {score} AS score
            FROM `githubarchive.day.2*`
            WHERE _TABLE_SUFFIX BETWEEN '{date_from}' AND '{date_to}'
            GROUP BY repo_id, month
        )
        GROUP BY month
    ), UNNEST(ranking) AS top
    GROUP BY top.repo_id
    ORDER BY cnt DESC
    LIMIT 50
"""

# BigQuery bills the scanned days, not the matched rows: one query for all repositories costs as
# much as a query for a single one
_STARS_BY_REPO = """
    SELECT
        repo.id,
        {score} AS stars,
        EXTRACT(YEAR FROM created_at) AS y,
        EXTRACT(DAYOFYEAR FROM created_at) AS doy
    FROM `githubarchive.day.2*`
    WHERE
        _TABLE_SUFFIX BETWEEN '{date_from}' AND '{date_to}'
        AND repo.id IN ({ids})
    GROUP BY repo.id, y, doy
"""


def _day_suffix(d: date) -> str:
    # tables are matched as `githubarchive.day.2*`, so the leading digit is cut off
    return d.strftime('%Y%m%d')[1:]


def most_starred_range(date_from: date, date_to: date) -> str:
    return _MOST_STARRED.format(
        score=SCORE, date_from=_day_suffix(date_from), date_to=_day_suffix(date_to)
    )


def most_starred_monthly(date_from: date, date_to: date) -> str:
    return _MOST_STARRED_MONTHLY.format(
        score=SCORE, date_from=_day_suffix(date_from), date_to=_day_suffix(date_to)
    )


def stars_by_repo_daily(repo_ids: list, date_from: date, date_to: date) -> str:
    return _STARS_BY_REPO.format(
        score=SCORE, ids=', '.join(str(int(i)) for i in repo_ids),
        date_from=_day_suffix(date_from), date_to=_day_suffix(date_to)
    )
