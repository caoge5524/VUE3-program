"""Track simulated order payments and preserve existing paid orders."""

import sqlalchemy as sa
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('orders', sa.Column('paid_at', sa.DateTime(), nullable=True))
    op.execute(sa.text('UPDATE orders SET paid_at = created_at'))


def downgrade():
    # Older versions treat every order as paid.
    bind = op.get_bind()
    if bind.scalar(sa.text('SELECT 1 FROM orders WHERE paid_at IS NULL LIMIT 1')):
        raise RuntimeError('Please resolve pending payments before downgrading.')
    op.drop_column('orders', 'paid_at')
