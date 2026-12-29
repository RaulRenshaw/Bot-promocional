"""Adopt or create the original product and publication tables."""

from alembic import op
import sqlalchemy as sa

revision = "0001_legacy_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table("products"):
        op.create_table(
            "products",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("marketplace", sa.String(30), nullable=False),
            sa.Column("external_id", sa.String(120), nullable=False),
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("price", sa.Float(), nullable=False),
            sa.Column("image_url", sa.Text(), nullable=True),
            sa.Column("affiliate_url", sa.Text(), nullable=False),
            sa.Column("score", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("status", sa.String(30), nullable=False, server_default="discovered"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("marketplace", "external_id", name="uq_marketplace_product"),
        )
        op.create_index("ix_products_marketplace", "products", ["marketplace"])
        op.create_index("ix_products_status", "products", ["status"])
    if not inspector.has_table("publications"):
        op.create_table(
            "publications",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("product_id", sa.Integer(), nullable=False),
            sa.Column("channel", sa.String(30), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="published"),
            sa.Column("error", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_publications_product_id", "publications", ["product_id"])
        op.create_index("ix_publications_channel", "publications", ["channel"])


def downgrade() -> None:
    # This revision can adopt pre-existing tables, so dropping them would risk user data.
    pass
