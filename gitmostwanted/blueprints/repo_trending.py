from flask import Blueprint, g, request, render_template
from sqlalchemy.orm import joinedload

from gitmostwanted.app import db
from gitmostwanted.models import report
from gitmostwanted.models.repo import Repo, RepoMean
from gitmostwanted.models.user import UserAttitude

repo_trending = Blueprint('repo_trending', __name__)


@repo_trending.route('/trending/', defaults={'rng': 'week'})
@repo_trending.route('/trending/<rng>/')
def list_by_range(rng):
    map_list = {
        'week': 'ReportAllWeekly',
        'month': 'ReportAllMonthly',
        'quarter': 'ReportAllQuarterly',
        'year': 'ReportAllYearly'
    }
    model = getattr(report, map_list.get(rng, map_list.get('week')))

    query = model.query.select_from(model).join(Repo)
    total = query.count()
    query = Repo.filter_by_args(query, request.args)
    languages = Repo.language_counts(query)
    query = Repo.filter_by_language(query, request.args)\
        .options(joinedload(model.repo).selectinload(Repo.topics))\
        .order_by(model.cnt_watch.desc())

    if not g.user:
        query = query.add_columns(db.null())
    else:
        query = UserAttitude.join_by_user_and_repo(query, g.user.id, Repo.id)\
            .with_entities(model, UserAttitude.attitude)

    entries = query.all()
    return render_template(
        'index.html', entries=entries, languages=languages, total=total, rng=rng,
        trends=RepoMean.trends([entry.id for entry, _ in entries])
    )
