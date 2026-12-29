"""Add retry state to the durable publication queue."""
from alembic import op
import sqlalchemy as sa

revision = "0005_publication_queue"
down_revision = "0004_offer_evaluation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("publications", sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("publications", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("publications", sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_publications_next_attempt_at", "publications", ["next_attempt_at"])


def downgrade() -> None:
    op.drop_index("ix_publications_next_attempt_at", table_name="publications")
    op.drop_column("publications", "last_attempt_at")
    op.drop_column("publications", "next_attempt_at")
    op.drop_column("publications", "attempts")
