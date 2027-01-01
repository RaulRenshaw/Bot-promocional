from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db import Base
from app.models import Coupon, Marketplace, Product, TrackedLink
from app.services.content import append_coupon, build_caption
from app.services.coupons import find_coupon_for_offer
from app.services.tracking import add_query_param, create_tracked_link, public_link, resolve_offer_url_for_channel
from app.collectors.base import Offer


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_coupon_selects_most_specific_active_and_skips_expired():
    with _session() as db:
        now = datetime.now(timezone.utc)
        db.add_all([
            Coupon(code="GERAL", store=None, active=True, expires_at=now + timedelta(days=2)),
            Coupon(code="SHOPEE", store="shopee", active=True, expires_at=now + timedelta(days=5)),
            Coupon(code="VENCIDO", store="shopee", active=True, expires_at=now - timedelta(days=1)),
            Coupon(code="INATIVO", store="shopee", active=False, expires_at=now + timedelta(days=5)),
        ])
        db.commit()
        assert find_coupon_for_offer(db, "shopee", "Fone").code == "SHOPEE"
        assert find_coupon_for_offer(db, "amazon", "Fone").code == "GERAL"


def test_coupon_only_matches_expired_when_nothing_valid():
    with _session() as db:
        db.add(Coupon(code="VENCIDO", store="shopee", active=True,
                      expires_at=datetime.now(timezone.utc) - timedelta(hours=1)))
        db.commit()
        assert find_coupon_for_offer(db, "shopee", "Fone") is None


def test_append_coupon_respects_caption_limit():
    caption = "x" * 1000
    result = append_coupon(caption, "PROMO10", "10% off", limit=1024)
    assert len(result) <= 1024
    assert "PROMO10" in result


def test_append_coupon_skips_when_no_room_for_code():
    caption = "x" * 1020
    assert append_coupon(caption, "PROMO10", limit=1024) == caption


def test_telegram_caption_uses_tracked_link_and_coupon():
    offer = Offer("shopee", "1", "Fone Teste", 49.9, "https://img.example/a.jpg",
                  "https://afiliado.example/x", "available")
    caption = append_coupon(build_caption(offer, "telegram", link_url="https://meu.link/r/abc"), "CUPOM10")
    assert "https://meu.link/r/abc" in caption
    assert "CUPOM10" in caption


def test_amazon_subtag_is_added_without_losing_existing_query():
    url = add_query_param("https://www.amazon.com.br/dp/B09?tag=meutag", "ascsubtag", "promobot-telegram")
    assert "tag=meutag" in url
    assert "ascsubtag=promobot-telegram" in url


def test_amazon_channel_resolution_keeps_original_link():
    with patch("app.services.tracking.settings.amazon_subtag_enabled", True):
        result = resolve_offer_url_for_channel(
            "amazon", "https://www.amazon.com.br/dp/B09?tag=meutag", "telegram")
    assert result == "https://www.amazon.com.br/dp/B09?tag=meutag&ascsubtag=promobot-telegram"


def test_shopee_channel_resolution_uses_official_short_link():
    with patch("app.services.tracking.settings.shopee_subids_enabled", True), \
            patch("app.collectors.shopee.generate_short_link", return_value="https://s.shopee.com.br/tracked") as mocked:
        result = resolve_offer_url_for_channel("shopee", "https://s.shopee.com.br/original", "telegram")
    assert result == "https://s.shopee.com.br/tracked"
    mocked.assert_called_once_with("https://s.shopee.com.br/original", ["telegram"])


def test_shopee_channel_resolution_falls_back_when_generation_fails():
    from app.core.errors import IntegrationError

    with patch("app.services.tracking.settings.shopee_subids_enabled", True), \
            patch("app.collectors.shopee.generate_short_link", side_effect=IntegrationError("shopee", "search")):
        result = resolve_offer_url_for_channel("shopee", "https://s.shopee.com.br/original", "telegram")
    assert result == "https://s.shopee.com.br/original"


def test_tracked_link_uses_target_when_redirect_disabled():
    with _session() as db:
        db.add(Marketplace(slug="shopee", name="Shopee"))
        product = Product(marketplace="shopee", external_id="1", title="Produto", price=10,
                          affiliate_url="https://s.shopee.com.br/x", score=80)
        db.add(product)
        db.flush()
        link = create_tracked_link(db, product_id=product.id, publication_id=None,
                                   channel="telegram", target_url="https://s.shopee.com.br/x")
        db.commit()
        assert db.scalar(select(TrackedLink).where(TrackedLink.token == link.token)) is not None
        assert public_link(link) == "https://s.shopee.com.br/x"


def test_tracked_link_uses_public_redirect_when_enabled():
    with _session() as db:
        db.add(Marketplace(slug="shopee", name="Shopee"))
        product = Product(marketplace="shopee", external_id="1", title="Produto", price=10,
                          affiliate_url="https://s.shopee.com.br/x", score=80)
        db.add(product)
        db.flush()
        link = create_tracked_link(db, product_id=product.id, publication_id=None,
                                   channel="telegram", target_url="https://s.shopee.com.br/x")
        with patch("app.services.tracking.settings.tracking_redirect_enabled", True), \
                patch("app.services.tracking.settings.public_base_url", "https://link.exemplo.com.br/"):
            assert public_link(link) == f"https://link.exemplo.com.br/r/{link.token}"
