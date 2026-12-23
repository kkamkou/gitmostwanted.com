from base64 import urlsafe_b64encode
from hashlib import sha256

from cryptography.fernet import Fernet

from gitmostwanted.app import app, celery, db
from gitmostwanted.lib.github.api import user_starred, user_starred_star
from gitmostwanted.models.repo import Repo
from gitmostwanted.models.user import UserAttitude


def _cipher():
    return Fernet(urlsafe_b64encode(sha256(app.config['SECRET_KEY'].encode()).digest()))


def token_encrypt(token: str) -> str:
    """Task arguments are stored by Redis and reported to Sentry, a token must not be readable."""
    return _cipher().encrypt(token.encode()).decode()


@celery.task()
def repo_starred_star(user_id: int, encrypted_token: str):
    access_token = _cipher().decrypt(encrypted_token.encode()).decode()
    starred, code = user_starred(access_token)
    if starred is None:
        return False

    # compared by id, names change
    starred_ids = {s['id'] for s in starred}
    attitudes = UserAttitude.list_liked_by_user(user_id)

    lst_in = db.session.query(Repo.id)\
        .filter(Repo.id.in_(starred_ids - {a.repo_id for a in attitudes})).all()
    for (repo_id,) in lst_in:
        db.session.merge(UserAttitude.like(user_id, repo_id))
    db.session.commit()

    lst_out = [a.repo.full_name for a in attitudes if a.repo_id not in starred_ids]
    for full_name in lst_out:
        user_starred_star(full_name, access_token)

    return len(lst_out), len(lst_in)
