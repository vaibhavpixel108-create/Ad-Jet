"""Add transactional publishing outbox."""

import sqlalchemy as sa

from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0003_transactional_outbox"

down_revision = "0002_campaign_authorization"

branch_labels = None

depends_on = None


TABLE_NAME = "mm_outbox_events"

INDEX_NAME = "ix_mm_outbox_ready"


def upgrade():

    bind = op.get_bind()

    inspector = sa.inspect(bind)

    if not inspector.has_table(TABLE_NAME):

        op.create_table(
            TABLE_NAME,

            sa.Column(
                "id",
                sa.String(36),
                primary_key=True
            ),

            sa.Column(
                "event_type",
                sa.String(100),
                nullable=False
            ),

            sa.Column(
                "aggregate_type",
                sa.String(100),
                nullable=False
            ),

            sa.Column(
                "aggregate_id",
                sa.String(100),
                nullable=False
            ),

            sa.Column(
                "payload",
                postgresql.JSONB(),
                nullable=False
            ),

            sa.Column(
                "status",
                sa.String(20),
                nullable=False,
                server_default="pending"
            ),

            sa.Column(
                "attempts",
                sa.Integer(),
                nullable=False,
                server_default="0"
            ),

            sa.Column(
                "available_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now()
            ),

            sa.Column(
                "locked_until",
                sa.DateTime(timezone=True),
                nullable=True
            ),

            sa.Column(
                "locked_by",
                sa.String(150),
                nullable=True
            ),

            sa.Column(
                "dispatched_at",
                sa.DateTime(timezone=True),
                nullable=True
            ),

            sa.Column(
                "last_error",
                sa.Text(),
                nullable=True
            ),

            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now()
            ),
        )

    inspector = sa.inspect(bind)

    indexes = {
        item["name"]
        for item in inspector.get_indexes(TABLE_NAME)
    }

    if INDEX_NAME not in indexes:

        op.create_index(
            INDEX_NAME,
            TABLE_NAME,
            [
                "status",
                "available_at",
                "locked_until"
            ],
            unique=False
        )


def downgrade():

    bind = op.get_bind()

    inspector = sa.inspect(bind)

    if inspector.has_table(TABLE_NAME):

        indexes = {
            item["name"]
            for item in inspector.get_indexes(TABLE_NAME)
        }

        if INDEX_NAME in indexes:
            op.drop_index(
                INDEX_NAME,
                table_name=TABLE_NAME
            )

        op.drop_table(TABLE_NAME)