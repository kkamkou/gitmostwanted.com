from flask import Blueprint, g, request, render_template
from sqlalchemy.orm import joinedload

from gitmostwanted.app import db
from gitmostwanted.lib import line_up, worth
from gitmostwanted.lib.chart import checks
from gitmostwanted.lib.filter import number_humanize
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
    if rng not in map_list:
        rng = 'week'
    model = getattr(report, map_list[rng])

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
    trends = RepoMean.trends([entry.id for entry, _ in entries])
    people = []
    for i, (entry, attitude) in enumerate(entries, 1):
        rank = trends.get(entry.id, [None])[-1]
        people.append(line_up.suspect(
            entry.repo, attitude, i, entry.cnt_watch,
            line='score {}'.format(number_humanize(entry.cnt_watch)),
            hint='activity rank {:.0f}'.format(rank) if rank is not None else None
        ))
    case = line_up.picked(people)
    rows = line_up.rows(people)
    units = []
    for row in rows:  # every wall has its own scale, otherwise one hit makes all others tiny
        top = max(p['rank'] for p in row) or 1
        units.append({r: number_humanize(round(top * r / 100)) for r in range(20, 101, 10)})
        for p in row:
            p['rank'] = 100 * p['rank'] / top

    return render_template(
        'index.html', languages=languages, total=total, rng=rng, found=len(entries), rule=worth,
        rows=rows, units=units, case=case, case_url=line_up.case_url,
        checks=checks(RepoMean.history(case['repo'].id)) if case else []
    )
