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
    SELECT repo.id, repo.name, {score} AS cnt
    FROM {source}
    GROUP BY repo.id, repo.name
    ORDER BY cnt DESC
    LIMIT 50
"""

_STARS_BY_REPO = """
    SELECT
        {score} AS stars,
        EXTRACT(YEAR FROM created_at) AS y,
        EXTRACT(DAYOFYEAR FROM created_at) AS doy,
        EXTRACT(MONTH FROM created_at) AS mon
    FROM `githubarchive.{tables}`
    WHERE
        _TABLE_SUFFIX BETWEEN '{date_from}' AND '{date_to}'
        AND repo.id = {id}
    GROUP BY y, mon, doy
"""


def _day_suffix(d: date) -> str:
    # tables are matched as `githubarchive.day.2*`, so the leading digit is cut off
    return d.strftime('%Y%m%d')[1:]


def most_starred_day(day: date) -> str:
    return _MOST_STARRED.format(
        score=SCORE, source='`githubarchive.day.{}`'.format(day.strftime('%Y%m%d'))
    )


def most_starred_range(date_from: date, date_to: date) -> str:
    return _MOST_STARRED.format(
        score=SCORE,
        source="`githubarchive.day.2*` WHERE _TABLE_SUFFIX BETWEEN '{}' AND '{}'"
        .format(_day_suffix(date_from), _day_suffix(date_to))
    )


def stars_by_repo_daily(repo_id: int, date_from: date, date_to: date) -> str:
    return _STARS_BY_REPO.format(
        score=SCORE, tables='day.2*', id=repo_id,
        date_from=_day_suffix(date_from), date_to=_day_suffix(date_to)
    )


def stars_by_repo_monthly(repo_id: int, date_from: date, date_to: date) -> str:
    return _STARS_BY_REPO.format(
        score=SCORE, tables='month.*', id=repo_id,
        date_from=date_from.strftime('%Y%m'), date_to=date_to.strftime('%Y%m')
    )
