"""Persist per-marketplace collection telemetry."""
from alembic import op
import sqlalchemy as sa

revision = "0007_collection_runs"
down_revision = "0006_performance_metrics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("marketplace", sa.String(60), nullable=False),
        sa.Column("keyword", sa.String(200), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("offers_found", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("offers_accepted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("publications_queued", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    for column in ("marketplace", "keyword", "status", "started_at"):
        op.create_index(f"ix_collection_runs_{column}", "collection_runs", [column])


def downgrade() -> None:
    for column in ("marketplace", "keyword", "status", "started_at"):
        op.drop_index(f"ix_collection_runs_{column}", table_name="collection_runs")
    op.drop_table("collection_runs")
