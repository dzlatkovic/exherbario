"""Roles on accounts: researcher, curator, reviewer (senior researcher) and admin replace the superuser flag.

Superusers receive every role; other accounts become researchers."""

from alembic import op
import sqlalchemy as sa

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("roles", sa.String(100), nullable=False, server_default="researcher"))
    op.execute("UPDATE users SET roles = 'researcher,curator,reviewer,admin' WHERE is_superuser")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("is_superuser")


def downgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("is_superuser", sa.Boolean(), server_default=sa.false()))
    # A superuser could do everything, so only accounts that hold every role become one again; any narrower
    # account (an accounts-only administrator, a curator) becomes an ordinary account rather than gaining rights.
    op.execute("UPDATE users SET is_superuser = (roles = 'researcher,curator,reviewer,admin')")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("roles")
