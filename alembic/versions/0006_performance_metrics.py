"""Store attributable channel metrics when a provider supplies them."""
from alembic import op
import sqlalchemy as sa

revision = "0006_performance_metrics"
down_revision = "0005_publication_queue"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "performance_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("publication_id", sa.Integer(), sa.ForeignKey("publications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id", ondelete="SET NULL"), nullable=True),
        sa.Column("channel", sa.String(30), nullable=True),
        sa.Column("metric_name", sa.String(60), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("source", sa.String(60), nullable=False, server_default="manual"),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("publication_id", "product_id", "channel", "metric_name", "observed_at"):
        op.create_index(f"ix_performance_metrics_{column}", "performance_metrics", [column])


def downgrade() -> None:
    for column in ("publication_id", "product_id", "channel", "metric_name", "observed_at"):
        op.drop_index(f"ix_performance_metrics_{column}", table_name="performance_metrics")
    op.drop_table("performance_metrics")
