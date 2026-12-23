"""Record campaign publishing authorization confirmation.

Revision ID: 0002_campaign_authorization
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_campaign_authorization"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("campaigns")}
    if "publishing_authorized_at" not in columns:
        op.add_column("campaigns", sa.Column("publishing_authorized_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("campaigns")}
    if "publishing_authorized_at" in columns:
        op.drop_column("campaigns", "publishing_authorized_at")
