from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import worker
from app.db import Base
from app.models import Channel, Coupon, Marketplace, Offer, Product, Publication, TrackedLink


def test_publication_cycle_attaches_coupon_and_creates_tracked_link(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        db.add_all([
            Marketplace(slug="shopee", name="Shopee"),
            Channel(slug="telegram", name="Telegram"),
            Coupon(code="TESTE10", store="shopee", active=True, discount_text="10% OFF"),
        ])
        product = Product(
            marketplace="shopee", external_id="123", title="Fone Teste", price=49.9,
            image_url="https://img.example/a.jpg", affiliate_url="https://s.shopee.com.br/original",
            score=90, status="queued",
        )
        db.add(product)
        db.flush()
        offer = Offer(product_id=product.id, price=49.9, availability="available",
                      observed_at=datetime.now(timezone.utc))
        db.add(offer)
        db.flush()
        db.add(Publication(product_id=product.id, offer_id=offer.id, channel="telegram",
                           status="queued", idempotency_key="flow-test"))
        db.commit()

    sent = []

    def fake_publish_photo(image_url, caption):
        sent.append((image_url, caption))
        return "tg-message-1"

    monkeypatch.setattr(worker, "SessionLocal", lambda: Session(engine))
    monkeypatch.setattr(worker, "publish_photo", fake_publish_photo)
    monkeypatch.setattr(worker, "resolve_offer_url_for_channel",
                        lambda marketplace, url, channel: "https://s.shopee.com.br/tracked-" + channel)

    result = worker.run_publication_cycle()

    assert result["published"] == 1
    assert len(sent) == 1
    image_url, caption = sent[0]
    assert image_url == "https://img.example/a.jpg"
    assert "https://s.shopee.com.br/tracked-telegram" in caption
    assert "TESTE10" in caption
    assert "posso ganhar comissão" not in caption

    with Session(engine) as db:
        publication = db.scalar(select(Publication))
        assert publication.status == "published"
        assert publication.external_message_id == "tg-message-1"
        link = db.scalar(select(TrackedLink))
        assert link is not None
        assert link.channel == "telegram"
        assert link.publication_id == publication.id
        assert link.product_id == publication.product_id
        assert link.target_url == "https://s.shopee.com.br/tracked-telegram"
