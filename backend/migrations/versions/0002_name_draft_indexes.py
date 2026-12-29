"""Name the InnoDB indexes supporting the two draft endpoint foreign keys."""

from alembic import op

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.execute('ALTER TABLE drafts RENAME INDEX run_id TO ix_drafts_origin, '
               'RENAME INDEX run_id_2 TO ix_drafts_destination')


def downgrade():
    op.execute('ALTER TABLE drafts RENAME INDEX ix_drafts_origin TO run_id, '
               'RENAME INDEX ix_drafts_destination TO run_id_2')
