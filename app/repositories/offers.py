from sqlalchemy.orm import Session

from app.collectors.base import Offer as CollectedOffer
from app.models import AffiliateLink, Offer, PriceHistory, Product


class OfferRepository:
    @staticmethod
    def record_observation(session: Session, product: Product, collected: CollectedOffer) -> Offer:
        product.title = collected.title[:500]
        product.price = collected.price
        product.image_url = collected.image_url
        product.affiliate_url = collected.affiliate_url
        offer = Offer(product=product, price=collected.price, currency="BRL")
        session.add(offer)
        session.flush()
        session.add(AffiliateLink(offer_id=offer.id, url=collected.affiliate_url))
        session.add(PriceHistory(product_id=product.id, offer_id=offer.id, price=collected.price, currency="BRL"))
        return offer
