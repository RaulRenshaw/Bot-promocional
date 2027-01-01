"""Coupons, product metadata and click tracking."""
from alembic import op
import sqlalchemy as sa

revision = "0009_coupons_click_tracking"
down_revision = "0008_instagram_promo_posts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("meta_json", sa.JSON(), nullable=True, server_default="{}"))

    op.create_table(
        "coupons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(80), nullable=False),
        sa.Column("store", sa.String(30), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("discount_text", sa.String(120), nullable=True),
        sa.Column("min_spend", sa.Float(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_coupons_store", "coupons", ["store"])
    op.create_index("ix_coupons_active", "coupons", ["active"])

    op.create_table(
        "tracked_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("token", sa.String(40), nullable=False),
        sa.Column("publication_id", sa.Integer(), sa.ForeignKey("publications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel", sa.String(30), nullable=False),
        sa.Column("target_url", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("token", name="uq_tracked_links_token"),
    )
    for column in ("token", "publication_id", "product_id", "channel"):
        op.create_index(f"ix_tracked_links_{column}", "tracked_links", [column])

    op.create_table(
        "link_clicks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tracked_link_id", sa.Integer(), sa.ForeignKey("tracked_links.id", ondelete="CASCADE"), nullable=False),
        sa.Column("clicked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("referrer", sa.Text(), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
    )
    op.create_index("ix_link_clicks_tracked_link_id", "link_clicks", ["tracked_link_id"])
    op.create_index("ix_link_clicks_clicked_at", "link_clicks", ["clicked_at"])


def downgrade() -> None:
    op.drop_index("ix_link_clicks_clicked_at", table_name="link_clicks")
    op.drop_index("ix_link_clicks_tracked_link_id", table_name="link_clicks")
    op.drop_table("link_clicks")
    for column in ("token", "publication_id", "product_id", "channel"):
        op.drop_index(f"ix_tracked_links_{column}", table_name="tracked_links")
    op.drop_table("tracked_links")
    op.drop_index("ix_coupons_active", table_name="coupons")
    op.drop_index("ix_coupons_store", table_name="coupons")
    op.drop_table("coupons")
    op.drop_column("products", "meta_json")
