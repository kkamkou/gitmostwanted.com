from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy.dialects.mysql import INTEGER, SMALLINT
from sqlalchemy.sql import expression, func
from werkzeug.datastructures import ImmutableMultiDict

from gitmostwanted.app import app, db
from gitmostwanted.lib.status import Status
from gitmostwanted.lib.text import TextWithoutSmilies, TextNormalized
from gitmostwanted.lib.url import Url
from gitmostwanted.lib.worth import BASELINE

TREND_DAYS = 400  # covers BASELINE monthly measurements


class RepoTopics(db.Model):
    __tablename__ = 'repos_topics'
    __table_args__ = (db.Index('ix_repos_topics_repo_id_title', 'repo_id', 'title'),)

    id = db.Column(db.BigInteger().with_variant(db.Integer, 'sqlite'), primary_key=True)
    repo_id = db.Column(
        db.BigInteger,
        db.ForeignKey('repos.id', name='fk_repos_topics_repo_id', ondelete='CASCADE'),
        nullable=False
    )
    title = db.Column(db.String(30), nullable=False, index=True)


class Repo(db.Model):
    __tablename__ = 'repos'

    id = db.Column(db.BigInteger, primary_key=True)
    awesome = db.Column(db.Boolean, nullable=False, server_default=expression.false(), index=True)
    checked_at = db.Column(db.DateTime, index=True)
    created_at = db.Column(db.DateTime, nullable=False, index=True)
    description = db.Column(db.String(250))
    forks_count = db.Column(INTEGER(unsigned=True), nullable=False, server_default='0', index=True)
    full_name = db.Column(db.String(140), nullable=False, index=True)
    homepage = db.Column(db.String(150))
    html_url = db.Column(db.String(160), nullable=False)
    language = db.Column(db.String(40))
    license = db.Column(db.String(20), index=True)
    mature = db.Column(db.Boolean, nullable=False, server_default=expression.false(), index=True)
    name = db.Column(db.String(100), nullable=False)
    open_issues_count = db.Column(INTEGER(unsigned=True), nullable=False, server_default='0')
    size = db.Column(INTEGER(unsigned=True), nullable=False, server_default='0')
    stargazers_count = db.Column(
        INTEGER(unsigned=True), nullable=False, server_default='0', index=True
    )
    status = db.Column(
        db.Enum('promising', 'new', 'unknown', 'deleted', 'hopeless'),
        server_default='new', nullable=False, index=True
    )
    status_updated_at = db.Column(db.DateTime)
    subscribers_count = db.Column(
        INTEGER(unsigned=True), nullable=False, server_default='0', index=True
    )
    topics = db.relationship(RepoTopics, cascade='all, delete-orphan')
    worth = db.Column(
        SMALLINT(display_width=2), index=True, nullable=False,
        server_default=str(app.config['REPOSITORY_WORTH_DEFAULT'])
    )

    def __setattr__(self, key, value):
        if key == 'status' and self.status != value:
            value = str(Status(value))
            self.status_updated_at = datetime.now()

        if key == 'homepage':
            try:
                value = str(Url(value))[:150] if value else None
            except ValueError:
                value = None

        if key == 'description':
            value = str(TextWithoutSmilies(str(TextNormalized(value[:250])))) if value else None

        if key == 'worth':
            value = min(value, app.config['REPOSITORY_WORTH_MAX'])

        super().__setattr__(key, value)

    @classmethod
    def filter_by_args(cls, q, args: ImmutableMultiDict):
        status = args.get('status')
        if status in ('promising', 'hopeless'):
            q = q.filter(cls.status == status)

        if bool(args.get('mature')):
            q = q.filter(cls.mature.is_(True))

        term = args.get('term', '').strip()
        if term:
            q = q.filter(cls.full_name.contains(term, autoescape=True))

        return q

    @classmethod
    def filter_by_language(cls, q, args: ImmutableMultiDict):
        lang = args.get('lang')
        return q if lang in (None, '', 'All') else q.filter(cls.language == lang)

    @classmethod
    def language_counts(cls, q) -> list:
        """(language, number of repositories) within an unordered `q`, the most common first."""
        cnt = func.count(cls.id)
        return q.with_entities(cls.language, cnt)\
            .filter(cls.language.isnot(None))\
            .group_by(cls.language)\
            .order_by(cnt.desc(), cls.language)\
            .all()

    def similar(self, limit: int = 5) -> list:
        """Listed repositories that share the most topics with this one."""
        return Repo.query.join(RepoTopics)\
            .filter(RepoTopics.title.in_([t.title for t in self.topics]))\
            .filter(Repo.id != self.id, Repo.mature.is_(True), Repo.awesome.is_(False))\
            .filter(Repo.status != 'deleted')\
            .filter(Repo.worth > app.config['REPOSITORY_WORTH_DEFAULT'])\
            .group_by(Repo.id)\
            .order_by(
                func.count(RepoTopics.id).desc(), Repo.worth.desc(), Repo.stargazers_count.desc()
            )\
            .limit(limit)\
            .all()

    @classmethod
    def get_one_by_full_name(cls, name):
        # a recreated repository has a new id, the retired one can still hold the same name
        return cls.query.filter(cls.full_name == name)\
            .order_by(cls.status == 'deleted', cls.id.desc())\
            .first()


class RepoStars(db.Model):
    __tablename__ = 'repos_stars'

    repo_id = db.Column(
        db.BigInteger, db.ForeignKey('repos.id', name='fk_repos_stars_repo_id', ondelete='CASCADE'),
        primary_key=True
    )
    stars = db.Column(
        SMALLINT(display_width=4, unsigned=True),
        nullable=False
    )
    year = db.Column(
        SMALLINT(display_width=4, unsigned=True),
        autoincrement=False, nullable=False, primary_key=True
    )
    day = db.Column(
        SMALLINT(display_width=3, unsigned=True),
        autoincrement=False, nullable=False, primary_key=True
    )


class RepoMean(db.Model):
    __tablename__ = 'repos_mean'

    repo = db.relationship(Repo)
    repo_id = db.Column(
        db.BigInteger, db.ForeignKey('repos.id', name='fk_repos_mean_repo_id', ondelete='CASCADE'),
        primary_key=True
    )
    created_at = db.Column(
        db.Date,
        default=date.today, nullable=False, primary_key=True
    )
    value = db.Column(db.Float(), nullable=False)
    # rank among the repositories measured in the same period, NULL = no signal (lib/worth.py)
    percentile = db.Column(db.Float(), nullable=True)

    @classmethod
    def history(cls, repo_id: int) -> list:
        """All measurements of a repository, oldest first."""
        return cls.query.filter(cls.repo_id == repo_id).order_by(cls.created_at).all()

    @classmethod
    def trends(cls, repo_ids: list) -> dict:
        """The percentiles of the last BASELINE measurements by repository, oldest first."""
        trends = defaultdict(list)
        rows = db.session.query(cls.repo_id, cls.percentile)\
            .filter(cls.repo_id.in_(repo_ids))\
            .filter(cls.created_at > date.today() - timedelta(days=TREND_DAYS))\
            .order_by(cls.created_at)
        for repo_id, percentile in rows:
            trends[repo_id].append(percentile)
        return {repo_id: ranks[-BASELINE:] for repo_id, ranks in trends.items()}
