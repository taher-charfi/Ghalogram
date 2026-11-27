"""customers have no login

Customers (growers, owners, khaddars) are profiles in `customers` and receive their reports by share
link. Their logins are removed, and `users.customer_id`, only used by them, is dropped.

Revision ID: 3b8c2d1e7a40
Revises: edaaaa974e82
Create Date: 2026-11-17 18:20:00
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3b8c2d1e7a40"
down_revision: Union[str, Sequence[str], None] = "edaaaa974e82"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DELETE FROM users WHERE role = 'customer'")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("customer_id")


def downgrade() -> None:
    # the removed logins are not restored
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(sa.Column("customer_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key("fk_users_customer_id", "customers", ["customer_id"], ["id"])
