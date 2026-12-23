"""Add durable worker leases."""

import sqlalchemy as sa

from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0004_worker_leases"

down_revision = "0003_transactional_outbox"

branch_labels = None

depends_on = None


TABLE_NAME = "mm_job_leases"


def upgrade():

    bind = op.get_bind()

    inspector = sa.inspect(bind)

    if not inspector.has_table(TABLE_NAME):

        op.create_table(
            TABLE_NAME,

            sa.Column(
                "job_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey(
                    "publish_jobs.id",
                    ondelete="CASCADE"
                ),
                primary_key=True
            ),

            sa.Column(
                "owner",
                sa.String(150),
                nullable=False
            ),

            sa.Column(
                "lease_until",
                sa.DateTime(timezone=True),
                nullable=False
            ),

            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now()
            )
        )


def downgrade():

    bind = op.get_bind()

    inspector = sa.inspect(bind)

    if inspector.has_table(TABLE_NAME):
        op.drop_table(TABLE_NAME)