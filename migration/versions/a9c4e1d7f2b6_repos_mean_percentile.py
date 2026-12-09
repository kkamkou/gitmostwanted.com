"""percentile column for repos_mean, backfilled from the history

Revision ID: a9c4e1d7f2b6
Revises: f3b8d4e0c2a5
Create Date: 2026-12-10 01:00:00.000000

"""
from bisect import bisect_left, bisect_right, insort
from collections import deque
from datetime import timedelta

import sqlalchemy as sa
from alembic import op

revision = 'a9c4e1d7f2b6'
down_revision = 'f3b8d4e0c2a5'
branch_labels = None
depends_on = None

# a frozen copy of the rule in gitmostwanted/lib/worth.py at the time of this migration
PEERS_DAYS, SIGNAL_FLOOR = 60, 0.1


def percentiles(rows):
    """(repo_id, created_at, value) rows sorted by date -> (repo_id, created_at, percentile)"""
    window, queue = [], deque()
    for repo_id, created_at, value in rows:
        while queue and queue[0][0] <= created_at - timedelta(days=PEERS_DAYS):
            window.pop(bisect_left(window, queue.popleft()[1]))
        if value < SIGNAL_FLOOR:
            yield repo_id, created_at, None
            continue
        if window:
            lo, hi = bisect_left(window, value), bisect_right(window, value)
            yield repo_id, created_at, 100 * (lo + (hi - lo) / 2) / len(window)
        else:
            yield repo_id, created_at, 50.0
        insort(window, value)
        queue.append((created_at, value))


def upgrade():
    op.add_column('repos_mean', sa.Column('percentile', sa.Float(), nullable=True))

    conn = op.get_bind()
    rows = conn.execute(sa.text(
        'SELECT repo_id, created_at, value FROM repos_mean ORDER BY created_at, repo_id'
    )).all()
    ranked = [
        {'repo_id': r, 'created_at': d, 'percentile': p}
        for r, d, p in percentiles(rows) if p is not None
    ]
    conn.execute(sa.text(
        'CREATE TEMPORARY TABLE repos_mean_percentile '
        '(repo_id BIGINT NOT NULL, created_at DATE NOT NULL, percentile FLOAT NOT NULL, '
        'PRIMARY KEY (repo_id, created_at))'
    ))
    for i in range(0, len(ranked), 5000):
        conn.execute(sa.text(
            'INSERT INTO repos_mean_percentile VALUES (:repo_id, :created_at, :percentile)'
        ), ranked[i:i + 5000])
    conn.execute(sa.text(
        'UPDATE repos_mean m JOIN repos_mean_percentile p '
        'ON p.repo_id = m.repo_id AND p.created_at = m.created_at SET m.percentile = p.percentile'
    ))
    conn.execute(sa.text('DROP TEMPORARY TABLE repos_mean_percentile'))


def downgrade():
    op.drop_column('repos_mean', 'percentile')
