from sqlalchemy import select
from sqlalchemy.orm import Session

from app.collectors.base import Offer as CollectedOffer
from app.models import AffiliateLink, Offer, PriceHistory, Product


class OfferRepository:
    @staticmethod
    def get_by_id(session: Session, offer_id: int) -> Offer | None:
        return session.get(Offer, offer_id)

    @staticmethod
    def record_observation(session: Session, product: Product, collected: CollectedOffer) -> Offer:
        product.title = collected.title[:500]
        product.price = collected.price
        product.image_url = collected.image_url
        product.affiliate_url = collected.affiliate_url
        observed_meta = {
            "commission_rate": collected.commission_rate,
            "sales": collected.sales,
            "rating": collected.rating,
            "discount_percent": collected.discount_percent,
            "shop_name": collected.shop_name,
            "shop_id": collected.shop_id,
            "product_url": collected.product_url,
        }
        merged_meta = dict(product.meta_json or {})
        merged_meta.update({key: value for key, value in observed_meta.items() if value is not None})
        product.meta_json = merged_meta
        offer = Offer(product=product, price=collected.price, currency="BRL")
        session.add(offer)
        session.flush()
        session.add(AffiliateLink(offer_id=offer.id, url=collected.affiliate_url))
        session.add(PriceHistory(product_id=product.id, offer_id=offer.id, price=collected.price, currency="BRL"))
        return offer

    @staticmethod
    def recent_prices(session: Session, product_id: int, limit: int = 20) -> list[float]:
        statement = (
            select(PriceHistory.price)
            .where(PriceHistory.product_id == product_id)
            .order_by(PriceHistory.observed_at.desc(), PriceHistory.id.desc())
            .limit(limit)
        )
        return list(session.scalars(statement).all())

    @staticmethod
    def price_history(session: Session, product_id: int, limit: int = 100) -> list[PriceHistory]:
        statement = (
            select(PriceHistory)
            .where(PriceHistory.product_id == product_id)
            .order_by(PriceHistory.observed_at.desc(), PriceHistory.id.desc())
            .limit(limit)
        )
        return list(session.scalars(statement).all())
