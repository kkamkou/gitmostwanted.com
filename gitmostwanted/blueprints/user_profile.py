import flask
from gitmostwanted.app import db
from gitmostwanted.models.user import User, UserAttitude
from gitmostwanted.models.repo import Repo

user_profile = flask.Blueprint('user_profile', __name__)


@user_profile.route('/<name>')
def overview(name):
    entity = User.query.filter_by(username=name).first_or_404()
    repos = Repo.query.join(UserAttitude)\
        .filter(UserAttitude.user_id == entity.id)\
        .filter(UserAttitude.attitude == 'like')\
        .order_by(Repo.language.desc())
    return flask.render_template('profile.html', account=entity, repos=repos)


@user_profile.route('/profile/github/sync')
def github_sync():
    if not flask.g.user:
        return flask.abort(403)

    # the sync itself is queued in user_oauth.authorized, once the token is received
    flask.session['sync_requested'] = True
    return flask.redirect(flask.url_for('user_oauth.login', scope='public_repo'))


@user_profile.route('/profile/remove', methods=['POST'])
def remove():
    if not flask.g.user:
        return flask.abort(403)

    db.session.delete(flask.g.user)
    db.session.commit()

    return flask.redirect(flask.url_for('user_oauth.logout'))
