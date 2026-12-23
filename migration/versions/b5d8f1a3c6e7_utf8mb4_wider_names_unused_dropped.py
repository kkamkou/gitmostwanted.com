"""utf8mb4 everywhere, wider names, unused columns and tables dropped

Revision ID: b5d8f1a3c6e7
Revises: a9c4e1d7f2b6
Create Date: 2026-12-23 13:00:00.000000

"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision = 'b5d8f1a3c6e7'
down_revision = 'a9c4e1d7f2b6'
branch_labels = None
depends_on = None

# (column, former length, new length, nullable), GitHub allows 39 characters for an owner
# and 100 for a repository
WIDTHS = (
    ('name', 80, 100, False), ('full_name', 120, 140, False), ('html_url', 150, 160, False),
    ('language', 25, 40, True)
)


def upgrade():
    # the first tables were created as utf8 (3 bytes), so emojis in descriptions were rejected
    tables = op.get_bind().execute(sa.text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_collation LIKE 'utf8mb3%'"
    )).scalars().all()
    for table in tables:
        op.execute(
            'ALTER TABLE `{}` CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci'
            .format(table)
        )

    for name, old, new, nullable in WIDTHS:
        op.alter_column(
            'repos', name, type_=sa.String(new), existing_type=sa.String(old),
            existing_nullable=nullable
        )

    # the same as in the models, otherwise --autogenerate reports them every time
    op.alter_column(
        'repos', 'worth', type_=mysql.SMALLINT(display_width=2),
        existing_type=mysql.TINYINT(display_width=1), existing_nullable=False,
        existing_server_default='3'
    )
    for table in ('report_all_quarterly', 'report_all_yearly'):
        op.execute('UPDATE {} SET cnt_watch = 0 WHERE cnt_watch IS NULL'.format(table))
        op.alter_column(table, 'cnt_watch', existing_type=sa.Integer(), nullable=False)

    op.drop_index(op.f('ix_repos_last_reset_at'), table_name='repos')
    op.drop_column('repos', 'last_reset_at')
    op.drop_column('repos', 'worth_max')
    op.drop_table('report_all_daily')
    op.drop_constraint('ix_email', 'users', type_='unique')
    op.drop_column('users', 'email')


def downgrade():
    # only the structure is restored, the data is gone
    op.add_column('users', sa.Column('email', sa.String(120), nullable=True))
    op.create_unique_constraint('ix_email', 'users', ['email'])
    op.create_table(
        'report_all_daily',
        sa.Column('cnt_watch', mysql.INTEGER(display_width=11), nullable=False),
        sa.Column('id', mysql.BIGINT(display_width=20), autoincrement=False, nullable=False),
        sa.ForeignKeyConstraint(['id'], ['repos.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.add_column(
        'repos',
        sa.Column('worth_max', mysql.SMALLINT(display_width=2), server_default='0', nullable=False)
    )
    op.add_column('repos', sa.Column('last_reset_at', sa.DateTime(), nullable=True))
    op.create_index(op.f('ix_repos_last_reset_at'), 'repos', ['last_reset_at'], unique=False)
    # the types and the character set stay, shrinking them could cut the data
