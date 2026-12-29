"""Persist ticket type and fare for each newly booked passenger."""

import sqlalchemy as sa
from alembic import op

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('order_passengers', sa.Column('ticket_type', sa.String(12), nullable=True))
    op.add_column('order_passengers', sa.Column('ticket_fen', sa.Integer(), nullable=True))


def downgrade():
    op.drop_column('order_passengers', 'ticket_fen')
    op.drop_column('order_passengers', 'ticket_type')
