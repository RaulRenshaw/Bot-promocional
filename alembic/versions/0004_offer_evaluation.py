"""Persist score components and decision reasons."""

from alembic import op
import sqlalchemy as sa

revision = "0004_offer_evaluation"
down_revision = "0003_publication_status_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("products", sa.Column("score_breakdown", sa.JSON(), nullable=False, server_default="{}"))
    op.add_column("products", sa.Column("score_reasons", sa.JSON(), nullable=False, server_default="[]"))
    op.get_bind().execute(sa.text(
        "INSERT INTO price_history (product_id, offer_id, price, currency, observed_at) "
        "SELECT p.id, NULL, p.price, 'BRL', p.created_at FROM products p "
        "WHERE NOT EXISTS (SELECT 1 FROM price_history h WHERE h.product_id = p.id)"
    ))


def downgrade() -> None:
    op.drop_column("products", "score_reasons")
    op.drop_column("products", "score_breakdown")
