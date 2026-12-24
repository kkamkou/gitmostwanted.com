from datetime import datetime
from urllib.parse import urlparse

from flask import abort, Blueprint, flash, g, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

from gitmostwanted.app import app, db, log
from gitmostwanted.lib import worth
from gitmostwanted.lib.awesome import is_awesome_list
from gitmostwanted.lib.chart import checks, timeline
from gitmostwanted.lib.github import api
from gitmostwanted.lib.regex import RepoFullName
from gitmostwanted.lib.url import is_same_host
from gitmostwanted.models.repo import Repo, RepoMean, RepoTopics
from gitmostwanted.models.user import UserAttitude

repo_information = Blueprint('repo_information', __name__)


@repo_information.route('/repository/details/<int:repo_id>')
def details_by_id(repo_id):
    repo = db.get_or_404(Repo, repo_id)
    return redirect(url_for('repo_information.details', full_name=repo.full_name), 301)


@repo_information.route('/repository/<path:full_name>')
def details(full_name):
    repo = Repo.get_one_by_full_name(full_name)
    if not repo:
        return abort(404)

    means = RepoMean.history(repo.id)
    rating = db.session.get(UserAttitude, (g.user.id, repo.id)) if g.user else None
    is_raw = request.args.get('chart') == 'raw'
    points = [
        (m.created_at, v) for m in means
        if (v := m.value if is_raw else m.percentile) is not None
    ]

    return render_template(
        'repository/details.html', entry=repo, rule=worth, means=means, is_raw=is_raw,
        checks=checks(means, is_raw), attitude=rating.attitude if rating else None,
        chart=timeline(points, None if is_raw else 100) if len(points) > 1 else None,
        similar=repo.similar() if repo.topics else [], back=url_back()
    )


def url_back():
    """The list on this site the visitor came from, if there is one."""
    url = request.referrer
    if not url or not is_same_host(url, request.host):
        return None
    return None if urlparse(url).path.startswith(('/repository/', '/static/')) else url


@repo_information.route('/repository', methods=['POST'])
def add():
    if not g.user:
        return abort(403)
    try:
        repo = create(RepoFullName(request.form.get('full_name', '')))
        log.info('Repository %s(%s) has been added by user %s', repo.id, repo.full_name, g.user.id)
        flash('The repository has been successfully added', 'success')
    except ValueError as err:
        flash(str(err), 'alert')
    return redirect(
        request.referrer
        if request.referrer and is_same_host(request.referrer, request.host)
        else url_for('repo_rating.top')
    )


def create(name: RepoFullName) -> Repo:
    if Repo.get_one_by_full_name(str(name)):
        raise ValueError('The repository is already in the database')
    info, code = api.repo_info(str(name))
    if not info and code != 404:
        raise ValueError('GitHub is not available at the moment, please try again later')
    return persist(validate(info))


def validate(info: dict) -> dict:
    if not info:
        raise ValueError('The repository is not found on GitHub')
    if db.session.get(Repo, info['id']) or Repo.get_one_by_full_name(info['full_name']):
        raise ValueError('The repository is already in the database')
    if info.get('fork') or info.get('archived') or info.get('disabled'):
        raise ValueError('Forked, archived, or disabled repositories are not supported')
    if info.get('stargazers_count', 0) < app.config['REPOSITORY_STARS_MIN']:
        raise ValueError(
            'The repository must have at least {} stars'.format(app.config['REPOSITORY_STARS_MIN'])
        )
    return info


def persist(info: dict) -> Repo:
    repo = Repo(
        id=info['id'],
        awesome=is_awesome_list(info['name'], info.get('language'), info.get('topics')),
        checked_at=datetime.now(),
        created_at=datetime.strptime(info['created_at'], '%Y-%m-%dT%H:%M:%SZ'),
        description=info.get('description'),
        forks_count=info.get('forks_count', 0),
        full_name=info['full_name'],
        homepage=info.get('homepage'),
        html_url=info['html_url'],
        language=info.get('language'),
        license=info['license'].get('key', 'unlicense')[:20] if info.get('license') else None,
        mature=True,
        name=info['name'],
        open_issues_count=info.get('open_issues_count', 0),
        size=info.get('size', 0),
        stargazers_count=info.get('stargazers_count', 0),
        subscribers_count=info.get('subscribers_count', 0),
        topics=[
            RepoTopics(title=t) for t in sorted({t[:30] for t in (info.get('topics') or []) if t})
        ]
    )
    db.session.add(repo)
    try:
        db.session.commit()
    except IntegrityError:  # submitted twice at the same time
        db.session.rollback()
        raise ValueError('The repository is already in the database')
    return repo
