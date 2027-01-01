"""Scheduled Instagram posts promoting the Telegram channel."""
from alembic import op
import sqlalchemy as sa

revision = "0008_instagram_promo_posts"
down_revision = "0007_collection_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "instagram_promo_posts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slot_key", sa.String(40), nullable=False),
        sa.Column("media_url", sa.Text(), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("external_media_id", sa.String(160), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("slot_key", name="uq_instagram_promo_slot_key"),
    )
    for column in ("slot_key", "status", "scheduled_for"):
        op.create_index(f"ix_instagram_promo_posts_{column}", "instagram_promo_posts", [column])


def downgrade() -> None:
    for column in ("slot_key", "status", "scheduled_for"):
        op.drop_index(f"ix_instagram_promo_posts_{column}", table_name="instagram_promo_posts")
    op.drop_table("instagram_promo_posts")
