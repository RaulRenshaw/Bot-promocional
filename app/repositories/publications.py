from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Publication


class PublicationRepository:
    @staticmethod
    def exists_for_key(session: Session, idempotency_key: str) -> bool:
        return session.scalar(
            select(Publication.id).where(Publication.idempotency_key == idempotency_key)
        ) is not None

    @staticmethod
    def record(session: Session, *, product_id: int, offer_id: int, channel: str,
               status: str, idempotency_key: str, error: str | None = None) -> Publication:
        publication = Publication(
            product_id=product_id,
            offer_id=offer_id,
            channel=channel,
            status=status,
            idempotency_key=idempotency_key,
            error=error,
        )
        session.add(publication)
        return publication
