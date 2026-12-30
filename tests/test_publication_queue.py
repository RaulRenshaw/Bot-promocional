from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Channel, Marketplace, Product, Offer, Publication


def test_publication_can_only_be_claimed_once():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Marketplace(slug="test", name="Test"))
        db.add(Channel(slug="telegram", name="Telegram"))
        product = Product(marketplace="test", external_id="1", title="Produto teste", price=10,
                          affiliate_url="https://example.com", score=80, status="queued")
        db.add(product)
        db.flush()
        offer = Offer(product_id=product.id, price=10)
        db.add(offer)
        db.flush()
        publication = Publication(product_id=product.id, offer_id=offer.id, channel="telegram",
                                  status="queued", idempotency_key="test-key")
        db.add(publication)
        db.commit()
        first = db.execute(update(Publication).where(Publication.id == publication.id,
                               Publication.status.in_(["queued", "retry"])).values(status="processing"))
        db.commit()
        second = db.execute(update(Publication).where(Publication.id == publication.id,
                                Publication.status.in_(["queued", "retry"])).values(status="processing"))
        db.commit()
        assert first.rowcount == 1
        assert second.rowcount == 0
        assert db.scalar(select(Publication.status).where(Publication.id == publication.id)) == "processing"
