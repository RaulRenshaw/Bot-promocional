"""Index publication status for dashboard counts."""

from alembic import op

revision = "0003_publication_status_index"
down_revision = "0002_persistent_offer_domain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index("ix_publications_status", "publications", ["status"])


def downgrade() -> None:
    op.drop_index("ix_publications_status", table_name="publications")
