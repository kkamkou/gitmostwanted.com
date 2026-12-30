from authlib.integrations.flask_client import OAuthError
from flask import Blueprint, flash, g, redirect, request, session, url_for

from gitmostwanted.app import app, db, log
from gitmostwanted.lib.url import is_same_host
from gitmostwanted.models.user import User
from gitmostwanted.services import oauth as service_oauth
from gitmostwanted.tasks.github import repo_starred_star, token_encrypt

user_oauth = Blueprint('user_oauth', __name__)

oauth = service_oauth.instance(app)
oauth.register('github', **app.config['GITHUB_OAUTH'])


# @todo #1:15min move before_request method to a general place or a middleware
@app.before_request
def load_user_from_session():
    # the GitHub token is not kept anymore, remove it from sessions created before
    if 'oauth_access_token' in session:
        session.pop('oauth_access_token')
    if str(request.url_rule) not in ['/logout']:
        g.user = db.session.get(User, session['user_id']) if 'user_id' in session else None
    return None


# @todo #2:15min move after_request method to a general place or a middleware
@app.after_request
def browser_cache_flush(response):
    if request.endpoint != 'static':
        response.headers['Cache-Control'] = 'no-cache'
    return response


@user_oauth.route('/logout')
def logout():
    session.pop('user_id', None)
    return redirect('/')


@user_oauth.route('/oauth/login')
def login():
    return oauth.github.authorize_redirect(
        redirect_uri=url_for('user_oauth.authorized', next=url_next(), _external=True),
        # the link can come from anywhere, it must not ask the user for other permissions
        scope='public_repo' if request.args.get('scope') == 'public_repo' else None
    )


@user_oauth.route('/oauth/authorized')
def authorized():
    next_url = url_next() or url_for('repo_rating.top')
    sync_requested = session.pop('sync_requested', False)

    try:
        token = oauth.github.authorize_access_token()
    except OAuthError as err:  # e.g. cancelled by the user or an outdated login page
        log.info('GitHub login is not completed: %s', err)
        flash('GitHub login was not completed, please try again', 'alert')
        return redirect(next_url)
    if token is None or 'access_token' not in token:
        return redirect(next_url)

    session.permanent = True

    result = oauth.github.get('user', token=token)
    if not result:
        return redirect(next_url)

    json = result.json()
    user = user_get_or_create(json['id'], json['login'])
    session['user_id'] = user.id

    if sync_requested:
        if 'public_repo' in token.get('scope', '').split(','):
            repo_starred_star.delay(user.id, token_encrypt(token['access_token']))
            flash('Synchronisation is successfully queued', 'success')
        else:
            flash('This action requires additional permissions', 'alert')
        return redirect(url_for('user_profile.overview', name=user.username))

    return redirect(next_url)


def user_get_or_create(uid: int, user_name: str):
    entity = User.query.filter_by(github_id=uid).first()
    if not entity:
        entity = User(github_id=uid, username=user_name)
        db.session.add(entity)
        db.session.commit()
    elif entity.username != user_name:
        entity.username = user_name
        db.session.commit()
    return entity


def url_next():
    url = request.args.get('next') or request.referrer
    return url if url and is_same_host(url, request.host) else None
