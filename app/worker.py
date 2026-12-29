import logging

from app.config import settings
from app.db import SessionLocal
from app.models import Product
from app.collectors.shopee import ShopeeCollector
from app.collectors.mercado_livre import MercadoLivreCollector
from app.collectors.amazon import AmazonCollector
from app.services.scoring import score_offer
from app.services.content import build_caption
from app.publishers.telegram import publish_photo
from app.core.errors import IntegrationError
from app.repositories.catalog import ChannelRepository, MarketplaceRepository, ProductRepository
from app.repositories.offers import OfferRepository
from app.repositories.publications import PublicationRepository

logger = logging.getLogger(__name__)

COLLECTORS = [ShopeeCollector(), MercadoLivreCollector(), AmazonCollector()]

def run_collection_cycle() -> dict:
    found = accepted = published = 0
    with SessionLocal() as db:
        for keyword in settings.terms:
            for collector in COLLECTORS:
                try:
                    offers = collector.search(keyword)
                except IntegrationError as exc:
                    logger.warning("Marketplace collection failed", extra={"event": "collection_failed", "context": {"marketplace": collector.__class__.__name__, "error_code": exc.code, "retryable": exc.retryable}})
                    continue
                for offer in offers:
                    found += 1
                    MarketplaceRepository.ensure(db, offer.marketplace)
                    product = ProductRepository.get_by_external_id(db, offer.marketplace, offer.external_id)
                    score = score_offer(offer.title, offer.price, offer.image_url, offer.affiliate_url)
                    is_new = product is None
                    if is_new:
                        product = ProductRepository.add(
                            db, marketplace=offer.marketplace, external_id=offer.external_id,
                            title=offer.title, price=offer.price, image_url=offer.image_url,
                            affiliate_url=offer.affiliate_url, score=score,
                            status="approved" if score >= settings.min_offer_score else "rejected",
                        )
                    else:
                        product.score = score
                    offer_record = OfferRepository.record_observation(db, product, offer)
                    if not is_new:
                        db.commit()
                        continue
                    if score < settings.min_offer_score:
                        db.commit()
                        continue
                    accepted += 1
                    ChannelRepository.ensure(db, "telegram")
                    idempotency_key = f"{offer.marketplace}:{offer.external_id}:telegram"
                    if PublicationRepository.exists_for_key(db, idempotency_key):
                        db.commit()
                        continue
                    try:
                        publish_photo(offer.image_url, build_caption(offer))
                        PublicationRepository.record(
                            db, product_id=product.id, offer_id=offer_record.id, channel="telegram",
                            status="published", idempotency_key=idempotency_key,
                        )
                        product.status = "published"
                        published += 1
                    except IntegrationError as exc:
                        logger.warning("Telegram publication failed", extra={"event": "publication_failed", "context": {"product_id": product.id, "error_code": exc.code, "retryable": exc.retryable}})
                        PublicationRepository.record(
                            db, product_id=product.id, offer_id=offer_record.id, channel="telegram",
                            status="failed", error=exc.code, idempotency_key=idempotency_key,
                        )
                        product.status = "publication_failed"
                    db.commit()
        return {"found": found, "accepted": accepted, "published": published}
