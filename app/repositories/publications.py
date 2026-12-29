from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Offer, Publication


class PublicationRepository:
    @staticmethod
    def exists_for_key(session: Session, idempotency_key: str) -> bool:
        return session.scalar(
            select(Publication.id).where(Publication.idempotency_key == idempotency_key)
        ) is not None

    @staticmethod
    def count_for_product(session: Session, product_id: int) -> int:
        return session.scalar(
            select(func.count()).select_from(Publication).where(Publication.product_id == product_id)
        ) or 0

    @staticmethod
    def last_attempt_at(session: Session, product_id: int) -> datetime | None:
        return session.scalar(
            select(Publication.created_at)
            .where(Publication.product_id == product_id)
            .order_by(Publication.created_at.desc(), Publication.id.desc())
            .limit(1)
        )

    @staticmethod
    def last_published_price(session: Session, product_id: int) -> float | None:
        statement = (
            select(Offer.price)
            .join(Publication, Publication.offer_id == Offer.id)
            .where(Publication.product_id == product_id, Publication.status == "published")
            .order_by(Publication.created_at.desc(), Publication.id.desc())
            .limit(1)
        )
        return session.scalar(statement)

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
