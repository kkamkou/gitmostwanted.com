from flask import Blueprint, g, render_template, request
from sqlalchemy.orm import selectinload
from sqlalchemy.sql import func

from gitmostwanted.app import app, db
from gitmostwanted.lib import line_up, worth
from gitmostwanted.lib.chart import checks
from gitmostwanted.models.repo import Repo, RepoMean, RepoTopics
from gitmostwanted.models.user import UserAttitude

repo_rating = Blueprint('repo_rating', __name__)


@repo_rating.route('/', defaults={'page': 1, 'sort_by': 'wanted', 'filter_worth_by': 'solid'})
@repo_rating.route('/top/<sort_by>/', defaults={'page': 1, 'filter_worth_by': 'solid'})
@repo_rating.route('/top/<sort_by>/<filter_worth_by>/<int(max=1000000):page>', defaults={'page': 1})
@repo_rating.route('/top/<sort_by>/<filter_worth_by>/<int(max=1000000):page>')
@repo_rating.route(
    '/topic/<topic>/', defaults={'page': 1, 'sort_by': 'wanted', 'filter_worth_by': 'solid'}
)
@repo_rating.route('/topic/<topic>/<sort_by>/<filter_worth_by>/<int(max=1000000):page>')
def top(page, sort_by, filter_worth_by, topic=None):
    # retired repositories keep their historical worth; they must not fill the ranking
    query = Repo.query\
        .filter(Repo.mature.is_(True))\
        .filter(Repo.status != 'deleted')
    velocity = func.coalesce(
        db.session.query(RepoMean.value)
        .filter(RepoMean.repo_id == Repo.id)
        .order_by(RepoMean.created_at.desc())
        .limit(1)
        .correlate(Repo)
        .scalar_subquery(),
        0.0
    )
    discovery = (
        (velocity * 10 + Repo.forks_count * 2 + Repo.subscribers_count * 5) * 1000.0 /
        (Repo.stargazers_count + 100)
    )
    sorts = {
        'wanted': [Repo.worth.desc(), discovery.desc(), Repo.stargazers_count.desc()],
        'momentum': [velocity.desc(), discovery.desc(), Repo.worth.desc()],
        'stars': [Repo.stargazers_count.desc()]
    }

    if sort_by not in sorts:
        sort_by = 'wanted'

    if filter_worth_by not in ('rising', 'solid'):
        filter_worth_by = 'solid'

    query = query.filter(
        (Repo.worth >= app.config['REPOSITORY_WORTH_SOLID']) if filter_worth_by == 'solid' else (
            (Repo.worth > app.config['REPOSITORY_WORTH_DEFAULT']) &
            (Repo.worth < app.config['REPOSITORY_WORTH_SOLID'])
        )
    )

    if topic:
        query = query.join(RepoTopics).filter(RepoTopics.title == topic)

    if not request.args.get('awesome'):
        query = query.filter(Repo.awesome.is_(False))

    total = query.count()
    query = Repo.filter_by_args(query, request.args)
    languages = Repo.language_counts(query)
    query = Repo.filter_by_language(query, request.args).options(selectinload(Repo.topics))

    query = query.order_by(*sorts[sort_by])

    if not g.user:
        query = query.add_columns(db.null())
    else:
        query = UserAttitude.join_by_user_and_repo(query, g.user.id, Repo.id)\
            .add_columns(UserAttitude.attitude)
    query = query.add_columns(velocity.label('velocity'))

    entries = query.paginate(page=page if page > 0 else 1, per_page=20, error_out=False)
    if entries.pages and entries.pages < entries.page:
        return top(entries.pages, sort_by, filter_worth_by, topic=topic)

    trends = RepoMean.trends([repo.id for repo, *_ in entries.items])
    people = [
        line_up.suspect(
            repo, attitude, (entries.page - 1) * entries.per_page + i,
            trends.get(repo.id, [None])[-1],
            hint='activity {}'.format(round(value, 1)) if value and value >= 0.1 else None
        ) for i, (repo, attitude, value) in enumerate(entries.items, 1)
    ]
    case = line_up.picked(people, people[0] if people else None)

    return render_template(
        'repository/top.html', languages=languages, total=total, rule=worth,
        rows=line_up.rows(people), case=case, case_url=line_up.case_url,
        checks=checks(RepoMean.history(case['repo'].id)) if case else [],
        repos=entries, sort_by=sort_by, filter_worth_by=filter_worth_by, topic=topic
    )
