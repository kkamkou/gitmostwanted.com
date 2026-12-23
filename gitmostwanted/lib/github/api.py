"""
@todo #113:120m GitHub API must be re-factored. The current architecture is too complicated to
 paginate.
"""

import requests

from gitmostwanted.app import app


def fetch(uri: str, method: str = 'get', token: str = None):
    """:rtype: (str|None, int)"""
    uri = 'https://api.github.com/{0}'.format(uri)
    auth = app.config['GITHUB_AUTH']
    headers = {'Accept': 'application/vnd.github.mercy-preview+json'}
    json = None

    if token:
        headers['Authorization'] = 'token {}'.format(token)
        auth = None

    try:
        result = getattr(requests, method.lower())(uri, auth=auth, headers=headers, timeout=10)
    except requests.RequestException as e:
        app.logger.info("Request to {} is failed ({}): {}".format(uri, method, str(e)))
        return None, 0

    try:
        result.raise_for_status()
        json = result.json() if result.status_code != 204 else None
    except requests.HTTPError as e:
        app.logger.info(
            "Request to {} is failed ({}, {}): {}\n{}\n"
            .format(result.url, method, str(e), result.status_code, result.text)
        )
        if result.status_code == 403:
            if result.headers.get('X-RateLimit-Remaining') == '0' or \
                    'Retry-After' in result.headers or 'rate limit' in result.text.lower():
                return None, 429
            if 'access blocked' in result.text.lower():  # taken down by GitHub
                return None, 451

    return json, result.status_code


def repo_info_by_id(repo_id: int):
    return fetch('repositories/{}'.format(repo_id))


def repo_info(full_name: str):
    return fetch('repos/{}'.format(full_name))


def user_starred(token: str = None):
    starred = []
    page = 1
    while True:
        chunk, code = fetch('user/starred?per_page=100&page={}'.format(page), token=token)
        if chunk is None:
            return None, code
        starred.extend(chunk)
        if len(chunk) < 100:
            return starred, code
        page += 1


def user_starred_star(full_name: str, token: str):
    return fetch('user/starred/{}'.format(full_name), method='PUT', token=token)
