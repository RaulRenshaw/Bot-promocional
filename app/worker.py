import logging

from sqlalchemy import select
from app.config import settings
from app.db import SessionLocal, Product, Publication
from app.collectors.shopee import ShopeeCollector
from app.collectors.mercado_livre import MercadoLivreCollector
from app.collectors.amazon import AmazonCollector
from app.services.scoring import score_offer
from app.services.content import build_caption
from app.publishers.telegram import publish_photo
from app.core.errors import IntegrationError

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
                    exists = db.scalar(select(Product).where(Product.marketplace == offer.marketplace,
                                                              Product.external_id == offer.external_id))
                    if exists:
                        continue
                    score = score_offer(offer.title, offer.price, offer.image_url, offer.affiliate_url)
                    product = Product(marketplace=offer.marketplace, external_id=offer.external_id,
                                      title=offer.title, price=offer.price, image_url=offer.image_url,
                                      affiliate_url=offer.affiliate_url, score=score,
                                      status="approved" if score >= settings.min_offer_score else "rejected")
                    db.add(product)
                    db.flush()
                    if score < settings.min_offer_score:
                        continue
                    accepted += 1
                    try:
                        publish_photo(offer.image_url, build_caption(offer))
                        db.add(Publication(product_id=product.id, channel="telegram", status="published"))
                        product.status = "published"
                        published += 1
                    except IntegrationError as exc:
                        logger.warning("Telegram publication failed", extra={"event": "publication_failed", "context": {"product_id": product.id, "error_code": exc.code, "retryable": exc.retryable}})
                        db.add(Publication(product_id=product.id, channel="telegram", status="failed", error=exc.code))
                        product.status = "publication_failed"
                    db.commit()
        return {"found": found, "accepted": accepted, "published": published}
