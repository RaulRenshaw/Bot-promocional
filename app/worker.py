import logging
from datetime import datetime, timedelta, timezone

from app.config import settings
from app.db import SessionLocal
from app.collectors.shopee import ShopeeCollector
from app.collectors.mercado_livre import MercadoLivreCollector
from app.collectors.amazon import AmazonCollector
from app.services.scoring import evaluate_offer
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
    seen_this_cycle: set[tuple[str, str]] = set()
    with SessionLocal() as db:
        for keyword in settings.terms:
            batches = []
            for collector in COLLECTORS:
                try:
                    offers = collector.search(keyword)
                except IntegrationError as exc:
                    logger.warning("Marketplace collection failed", extra={"event": "collection_failed", "context": {"marketplace": collector.__class__.__name__, "error_code": exc.code, "retryable": exc.retryable}})
                    continue
                batches.append((collector, offers))

            for collector, offers in batches:
                peer_prices = [offer.price for offer in offers if offer.price > 0]
                for offer in offers:
                    product_key = (offer.marketplace, offer.external_id)
                    if product_key in seen_this_cycle:
                        continue
                    seen_this_cycle.add(product_key)
                    found += 1
                    MarketplaceRepository.ensure(db, offer.marketplace)
                    product = ProductRepository.get_by_external_id(db, offer.marketplace, offer.external_id)
                    is_new = product is None
                    previous_price = product.price if product is not None else None
                    history_prices = OfferRepository.recent_prices(db, product.id) if product is not None else []
                    publication_count = PublicationRepository.count_for_product(db, product.id) if product is not None else 0
                    last_published_price = PublicationRepository.last_published_price(db, product.id) if product is not None else None
                    last_attempt_at = PublicationRepository.last_attempt_at(db, product.id) if product is not None else None
                    if last_attempt_at and last_attempt_at.tzinfo is None:
                        last_attempt_at = last_attempt_at.replace(tzinfo=timezone.utc)
                    cooldown = timedelta(hours=settings.min_republication_interval_hours)
                    published_recently = bool(
                        last_attempt_at and last_attempt_at >= datetime.now(timezone.utc) - cooldown
                    )
                    evaluation = evaluate_offer(
                        offer,
                        keyword=keyword,
                        peer_prices=peer_prices,
                        historical_prices=history_prices,
                        publication_count=publication_count,
                        published_recently=published_recently,
                    )
                    if is_new:
                        product = ProductRepository.add(
                            db, marketplace=offer.marketplace, external_id=offer.external_id,
                            title=offer.title, price=offer.price, image_url=offer.image_url,
                            affiliate_url=offer.affiliate_url, score=evaluation.score,
                            status="approved" if evaluation.approved else "rejected",
                        )
                    product.score = evaluation.score
                    product.score_breakdown = evaluation.breakdown
                    product.score_reasons = list(evaluation.reasons)
                    product.status = "approved" if evaluation.approved else "rejected"
                    offer_record = OfferRepository.record_observation(db, product, offer)
                    if not evaluation.approved:
                        db.commit()
                        continue
                    accepted += 1

                    should_publish = is_new or publication_count == 0
                    reference_price = last_published_price or (previous_price if publication_count == 0 else None)
                    if not should_publish and reference_price is not None and reference_price > offer.price:
                        price_drop = (reference_price - offer.price) / reference_price * 100
                        should_publish = price_drop >= settings.min_price_drop_percent and not published_recently
                    if not should_publish:
                        product.score_reasons = [*product.score_reasons, "republication_price_or_cooldown_rule"]
                        db.commit()
                        continue

                    ChannelRepository.ensure(db, "telegram")
                    idempotency_key = f"{offer.marketplace}:{offer.external_id}:telegram:{offer_record.id}"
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
