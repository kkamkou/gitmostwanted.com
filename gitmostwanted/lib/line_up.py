"""
The line-up of repositories (macros/suspect.html), one of them can have its case file open.
"""
from urllib.parse import urlencode

from flask import request, url_for

from gitmostwanted.lib.filter import number_humanize

ROW = 10


def case_url(name: str) -> str:
    """The current list with the case file of `name` open, all other parameters are kept."""
    return '{}?{}#case'.format(
        url_for(request.endpoint, **request.view_args),
        urlencode({**request.args.to_dict(), 'case': name}, safe='/')
    )


def suspect(repo, attitude, number, rank, line: str = None, hint: str = None) -> dict:
    stars = '{} stars'.format(number_humanize(repo.stargazers_count))
    return {
        'repo': repo, 'number': number, 'name': repo.full_name, 'language': repo.language,
        'line': line or (stars if repo.stargazers_count else ''), 'hint': hint, 'rank': rank,
        'attitude': attitude, 'status': repo.status, 'awesome': repo.awesome, 'variant': repo.id
    }


def rows(people: list) -> list:
    """Rows of ten; `bulk` puts the stars between the smallest (0) and the largest (1) of a row."""
    result = [people[i:i + ROW] for i in range(0, len(people), ROW)]
    for row in result:
        stars = [p['repo'].stargazers_count for p in row]
        low, span = min(stars), max(stars) - min(stars)
        for p, count in zip(row, stars):
            p['bulk'] = (count - low) / span if span else 0.5
    return result


def picked(people: list, default: dict = None) -> dict:
    """The suspect named in ?case=, names that are not on this page are ignored."""
    name = request.args.get('case')
    return next((p for p in people if p['name'] == name), default)
