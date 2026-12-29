"""Add normalized catalog, offer, integration, and publication history tables."""

from alembic import op
import sqlalchemy as sa

revision = "0002_persistent_offer_domain"
down_revision = "0001_legacy_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "marketplaces",
        sa.Column("slug", sa.String(30), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "categories",
        sa.Column("slug", sa.String(80), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "channels",
        sa.Column("slug", sa.String(30), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_table(
        "campaigns",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_campaigns_status", "campaigns", ["status"])
    op.create_table(
        "offers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("availability", sa.String(30), nullable=False, server_default="available"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_offers_product_id", "offers", ["product_id"])
    op.create_index("ix_offers_observed_at", "offers", ["observed_at"])
    op.create_table(
        "affiliate_links",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("offer_id", sa.Integer(), sa.ForeignKey("offers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("validation_status", sa.String(30), nullable=False, server_default="unverified"),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("offer_id", "url", name="uq_offer_affiliate_url"),
    )
    op.create_index("ix_affiliate_links_offer_id", "affiliate_links", ["offer_id"])
    op.create_table(
        "price_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("offer_id", sa.Integer(), sa.ForeignKey("offers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="BRL"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_price_history_product_id", "price_history", ["product_id"])
    op.create_index("ix_price_history_observed_at", "price_history", ["observed_at"])
    op.create_table(
        "automation_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_type", sa.String(60), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.create_index("ix_automation_jobs_job_type", "automation_jobs", ["job_type"])
    op.create_index("ix_automation_jobs_status", "automation_jobs", ["status"])
    op.create_index("ix_automation_jobs_scheduled_at", "automation_jobs", ["scheduled_at"])
    op.create_table(
        "integrations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider", sa.String(60), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(30), nullable=False, server_default="not_configured"),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
    )

    bind = op.get_bind()
    products = bind.execute(sa.text("SELECT DISTINCT marketplace FROM products")).scalars().all()
    for slug in products:
        bind.execute(sa.text("INSERT INTO marketplaces (slug, name, enabled, created_at) VALUES (:slug, :name, :enabled, CURRENT_TIMESTAMP)"),
                     {"slug": slug, "name": slug.replace("_", " ").title(), "enabled": True})
    channels = bind.execute(sa.text("SELECT DISTINCT channel FROM publications")).scalars().all()
    for slug in channels:
        bind.execute(sa.text("INSERT INTO channels (slug, name, enabled) VALUES (:slug, :name, :enabled)"),
                     {"slug": slug, "name": slug.title(), "enabled": True})

    with op.batch_alter_table("products") as batch:
        batch.add_column(sa.Column("category_slug", sa.String(80), nullable=True))
        batch.create_foreign_key("fk_products_marketplace", "marketplaces", ["marketplace"], ["slug"])
        batch.create_foreign_key("fk_products_category", "categories", ["category_slug"], ["slug"])
    with op.batch_alter_table("publications") as batch:
        batch.add_column(sa.Column("offer_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("campaign_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("idempotency_key", sa.String(200), nullable=True))
        batch.add_column(sa.Column("external_message_id", sa.String(160), nullable=True))
        batch.create_foreign_key("fk_publications_product", "products", ["product_id"], ["id"], ondelete="CASCADE")
        batch.create_foreign_key("fk_publications_channel", "channels", ["channel"], ["slug"])
        batch.create_foreign_key("fk_publications_offer", "offers", ["offer_id"], ["id"], ondelete="SET NULL")
        batch.create_foreign_key("fk_publications_campaign", "campaigns", ["campaign_id"], ["id"], ondelete="SET NULL")
        batch.create_unique_constraint("uq_publication_idempotency_key", ["idempotency_key"])


def downgrade() -> None:
    with op.batch_alter_table("publications") as batch:
        batch.drop_constraint("uq_publication_idempotency_key", type_="unique")
        batch.drop_constraint("fk_publications_campaign", type_="foreignkey")
        batch.drop_constraint("fk_publications_offer", type_="foreignkey")
        batch.drop_constraint("fk_publications_channel", type_="foreignkey")
        batch.drop_constraint("fk_publications_product", type_="foreignkey")
        batch.drop_column("external_message_id")
        batch.drop_column("idempotency_key")
        batch.drop_column("campaign_id")
        batch.drop_column("offer_id")
    with op.batch_alter_table("products") as batch:
        batch.drop_constraint("fk_products_category", type_="foreignkey")
        batch.drop_constraint("fk_products_marketplace", type_="foreignkey")
        batch.drop_column("category_slug")
    for table in ("integrations", "automation_jobs", "price_history", "affiliate_links", "offers", "campaigns", "channels", "categories", "marketplaces"):
        op.drop_table(table)
