"""Add multi-Reel campaign support."""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0005_multi_reel_campaigns"
down_revision = "0004_worker_leases"

branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # 1. Create the campaign_reels table.
    if not inspector.has_table("campaign_reels"):
        op.create_table(
            "campaign_reels",

            sa.Column(
                "id",
                postgresql.UUID(as_uuid=True),
                primary_key=True,
            ),

            sa.Column(
                "campaign_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("campaigns.id", ondelete="CASCADE"),
                nullable=False,
            ),

            sa.Column(
                "video_asset_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("media_assets.id", ondelete="RESTRICT"),
                nullable=False,
            ),

            sa.Column(
                "cover_asset_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("media_assets.id", ondelete="SET NULL"),
                nullable=True,
            ),

            sa.Column(
                "caption",
                sa.Text(),
                nullable=False,
                server_default="",
            ),

            sa.Column(
                "scheduled_at",
                sa.DateTime(timezone=True),
                nullable=True,
            ),

            sa.Column(
                "account_ids",
                postgresql.JSONB(),
                nullable=False,
                server_default=sa.text("'[]'::jsonb"),
            ),

            sa.Column(
                "position",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),

            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),

            sa.UniqueConstraint(
                "campaign_id",
                "position",
                name="uq_campaign_reel_position",
            ),
        )

    # 2. Add nullable campaign_reel_id to existing jobs.
    job_columns = {
        column["name"]
        for column in inspector.get_columns("publish_jobs")
    }

    if "campaign_reel_id" not in job_columns:
        op.add_column(
            "publish_jobs",
            sa.Column(
                "campaign_reel_id",
                postgresql.UUID(as_uuid=True),
                nullable=True,
            ),
        )

        op.create_foreign_key(
            "fk_publish_jobs_campaign_reel",
            "publish_jobs",
            "campaign_reels",
            ["campaign_reel_id"],
            ["id"],
            ondelete="CASCADE",
        )

    # 3. Prepare lightweight table definitions for backfilling.
    campaigns = sa.table(
        "campaigns",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("caption", sa.Text()),
        sa.column("video_asset_id", postgresql.UUID(as_uuid=True)),
        sa.column("cover_asset_id", postgresql.UUID(as_uuid=True)),
        sa.column("account_ids", postgresql.JSONB()),
        sa.column("scheduled_at", sa.DateTime(timezone=True)),
    )

    campaign_reels = sa.table(
        "campaign_reels",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("campaign_id", postgresql.UUID(as_uuid=True)),
        sa.column("video_asset_id", postgresql.UUID(as_uuid=True)),
        sa.column("cover_asset_id", postgresql.UUID(as_uuid=True)),
        sa.column("caption", sa.Text()),
        sa.column("scheduled_at", sa.DateTime(timezone=True)),
        sa.column("account_ids", postgresql.JSONB()),
        sa.column("position", sa.Integer()),
    )

    publish_jobs = sa.table(
        "publish_jobs",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("campaign_id", postgresql.UUID(as_uuid=True)),
        sa.column("campaign_reel_id", postgresql.UUID(as_uuid=True)),
    )

    # 4. Backfill one Reel for every existing campaign.
    existing_campaigns = bind.execute(
        sa.select(
            campaigns.c.id,
            campaigns.c.caption,
            campaigns.c.video_asset_id,
            campaigns.c.cover_asset_id,
            campaigns.c.account_ids,
            campaigns.c.scheduled_at,
        )
    ).mappings().all()

    for campaign in existing_campaigns:

        reel_id = uuid.uuid4()

        bind.execute(
            sa.insert(campaign_reels).values(
                id=reel_id,
                campaign_id=campaign["id"],
                video_asset_id=campaign["video_asset_id"],
                cover_asset_id=campaign["cover_asset_id"],
                caption=campaign["caption"],
                scheduled_at=campaign["scheduled_at"],
                account_ids=campaign["account_ids"] or [],
                position=0,
            )
        )

        # Associate all old jobs with their campaign's first Reel.
        bind.execute(
            sa.update(publish_jobs)
            .where(
                publish_jobs.c.campaign_id == campaign["id"],
                publish_jobs.c.campaign_reel_id.is_(None),
            )
            .values(campaign_reel_id=reel_id)
        )

    # 5. Make Reel association mandatory after backfilling.
    op.alter_column(
        "publish_jobs",
        "campaign_reel_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )

    # 6. Replace old campaign-account uniqueness.
    current_constraints = {
        constraint["name"]
        for constraint in sa.inspect(bind).get_unique_constraints(
            "publish_jobs"
        )
    }

    if "uq_publish_job_campaign_account" in current_constraints:
        op.drop_constraint(
            "uq_publish_job_campaign_account",
            "publish_jobs",
            type_="unique",
        )

    if "uq_publish_job_reel_account" not in current_constraints:
        op.create_unique_constraint(
            "uq_publish_job_reel_account",
            "publish_jobs",
            ["campaign_reel_id", "account_id"],
        )

    # 7. Add an index for Reel-specific job lookups.
    existing_indexes = {
        index["name"]
        for index in sa.inspect(bind).get_indexes("publish_jobs")
    }

    if "ix_publish_jobs_campaign_reel" not in existing_indexes:
        op.create_index(
            "ix_publish_jobs_campaign_reel",
            "publish_jobs",
            ["campaign_reel_id"],
        )

def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    # Never discard multi-Reel campaign data during downgrade.
    if inspector.has_table("campaign_reels"):
        multi_reel_campaign = bind.execute(
            sa.text("""
                SELECT campaign_id
                FROM campaign_reels
                GROUP BY campaign_id
                HAVING COUNT(*) > 1
                LIMIT 1
            """)
        ).first()

        if multi_reel_campaign:
            raise RuntimeError(
                "Downgrade blocked: multi-Reel campaigns exist. "
                "Export or migrate their Reel data before downgrading."
            )

    if inspector.has_table("publish_jobs"):

        indexes = {
            item["name"]
            for item in sa.inspect(bind).get_indexes("publish_jobs")
        }

        if "ix_publish_jobs_campaign_reel" in indexes:
            op.drop_index(
                "ix_publish_jobs_campaign_reel",
                table_name="publish_jobs",
            )

        constraints = {
            item["name"]
            for item in sa.inspect(bind).get_unique_constraints(
                "publish_jobs"
            )
        }

        if "uq_publish_job_reel_account" in constraints:
            op.drop_constraint(
                "uq_publish_job_reel_account",
                "publish_jobs",
                type_="unique",
            )

        if "uq_publish_job_campaign_account" not in constraints:
            op.create_unique_constraint(
                "uq_publish_job_campaign_account",
                "publish_jobs",
                ["campaign_id", "account_id"],
            )

        foreign_keys = {
            item["name"]
            for item in sa.inspect(bind).get_foreign_keys("publish_jobs")
        }

        if "fk_publish_jobs_campaign_reel" in foreign_keys:
            op.drop_constraint(
                "fk_publish_jobs_campaign_reel",
                "publish_jobs",
                type_="foreignkey",
            )

        columns = {
            item["name"]
            for item in sa.inspect(bind).get_columns("publish_jobs")
        }

        if "campaign_reel_id" in columns:
            op.drop_column(
                "publish_jobs",
                "campaign_reel_id",
            )

    if inspector.has_table("campaign_reels"):
        op.drop_table("campaign_reels")