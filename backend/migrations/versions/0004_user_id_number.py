"""Add a unique identity number for sign-in."""

import sqlalchemy as sa
from alembic import op

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('users', sa.Column('id_number', sa.String(18), nullable=True))
    op.create_unique_constraint('uq_users_id_number', 'users', ['id_number'])
    users = sa.table('users', sa.column('username'), sa.column('id_number'))
    op.execute(users.update().where(users.c.username == 'rail_demo')
               .values(id_number='000000200001010013'))


def downgrade():
    op.drop_constraint('uq_users_id_number', 'users', type_='unique')
    op.drop_column('users', 'id_number')
