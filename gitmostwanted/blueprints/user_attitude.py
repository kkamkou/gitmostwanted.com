from flask import abort, Blueprint, g, jsonify, render_template, request
from sqlalchemy.orm import selectinload

from gitmostwanted.app import db
from gitmostwanted.lib import line_up, worth
from gitmostwanted.lib.chart import checks
from gitmostwanted.models.repo import Repo, RepoMean
from gitmostwanted.models.user import UserAttitude

user_attitude = Blueprint('user_attitude', __name__)


def verify_attitude(attitude):
    return attitude in ['like', 'dislike', 'neutral']


@user_attitude.before_request
def verify_user():
    if not g.user:
        return abort(403)


@user_attitude.route('/attitude/<int:repo_id>/<attitude>', methods=['POST'])
def change(repo_id, attitude):
    if not verify_attitude(attitude):
        return abort(403)

    if not db.session.get(Repo, repo_id):
        return abort(404)

    db.session.merge(UserAttitude(user_id=g.user.id, repo_id=repo_id, attitude=attitude))
    db.session.commit()

    return jsonify(attitude=attitude)


@user_attitude.route('/attitude/<int:repo_id>', methods=['DELETE'])
def remove(repo_id):
    UserAttitude.query.filter_by(user_id=g.user.id, repo_id=repo_id).delete()
    db.session.commit()

    return jsonify(attitude=None)


@user_attitude.route('/unchecked/', defaults={'page': 1})
@user_attitude.route('/unchecked/<int(max=1000000):page>')
def list_unchecked(page):
    return list_by_attitude(None, page)


@user_attitude.route('/attitude/<attitude>', defaults={'page': 1})
@user_attitude.route('/attitude/<attitude>/<int(max=1000000):page>')
def list_attitude(attitude, page):
    if not verify_attitude(attitude):
        return abort(403)
    return list_by_attitude(attitude, page)


def list_by_attitude(attitude, page):
    q = UserAttitude.join_by_user_and_repo(Repo.query, g.user.id, Repo.id)\
        .add_columns(UserAttitude.attitude if attitude else db.null())\
        .filter(UserAttitude.attitude == attitude)
    if not attitude:
        q = q.filter(Repo.status != 'deleted')

    q = Repo.filter_by_args(q, request.args)
    languages = Repo.language_counts(q)
    q = Repo.filter_by_language(q, request.args)\
        .options(selectinload(Repo.topics))\
        .order_by(Repo.worth.desc())\
        .order_by(Repo.stargazers_count.desc())

    entries = q.paginate(page=page if page > 0 else 1, per_page=20, error_out=False)
    if entries.pages and entries.pages < entries.page:
        return list_by_attitude(attitude, entries.pages)

    trends = RepoMean.trends([repo.id for repo, _ in entries.items])
    people = [
        line_up.suspect(
            repo, value, (entries.page - 1) * entries.per_page + i if attitude else '?',
            trends.get(repo.id, [None])[-1]
        ) for i, (repo, value) in enumerate(entries.items, 1)
    ]
    case = line_up.picked(people) if attitude else None

    return render_template(
        'repository/attitude.html', repos=entries, attitude=attitude, languages=languages,
        rule=worth, rows=line_up.rows(people), people=people, case=case,
        case_url=line_up.case_url,
        checks=checks(RepoMean.history(case['repo'].id)) if case else []
    )
