import logging
import time
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func, update

from app.config import settings
from app.db import SessionLocal
from app.collectors.shopee import ShopeeCollector
from app.collectors.mercado_livre import MercadoLivreCollector
from app.collectors.amazon import AmazonCollector
from app.services.scoring import evaluate_offer
from app.services.content import build_caption
from app.publishers.telegram import publish_photo
from app.publishers.meta import publish_instagram, publish_whatsapp
from app.core.errors import IntegrationError
from app.repositories.catalog import ChannelRepository, MarketplaceRepository, ProductRepository
from app.repositories.offers import OfferRepository
from app.repositories.publications import PublicationRepository
from app.models import Publication, AutomationJob, CollectionRun, Offer

logger = logging.getLogger(__name__)

COLLECTORS = [ShopeeCollector(), MercadoLivreCollector(), AmazonCollector()]
COLLECTOR_SLUGS = {
    "ShopeeCollector": "shopee",
    "MercadoLivreCollector": "mercado_livre",
    "AmazonCollector": "amazon",
}


def run_collection_job() -> dict:
    with SessionLocal() as db:
        job = AutomationJob(job_type="collection", status="running", started_at=datetime.now(timezone.utc), attempts=1)
        db.add(job)
        db.commit()
        job_id = job.id
    try:
        result = run_collection_cycle()
        with SessionLocal() as db:
            job = db.get(AutomationJob, job_id)
            job.status = "succeeded"
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        return result
    except Exception as exc:
        with SessionLocal() as db:
            job = db.get(AutomationJob, job_id)
            job.status = "failed"
            job.last_error = type(exc).__name__
            job.finished_at = datetime.now(timezone.utc)
            db.commit()
        raise

def run_collection_cycle() -> dict:
    found = accepted = queued = 0
    seen_this_cycle: set[tuple[str, str]] = set()
    with SessionLocal() as db:
        for keyword in settings.terms:
            for collector in COLLECTORS:
                started = datetime.now(timezone.utc)
                timer = time.perf_counter()
                run = CollectionRun(marketplace=COLLECTOR_SLUGS.get(collector.__class__.__name__, "unknown"),
                                    keyword=keyword, status="running", started_at=started)
                db.add(run)
                db.commit()
                try:
                    offers = collector.search(keyword)
                except IntegrationError as exc:
                    run.status = "failed"
                    run.error_code = exc.code
                    run.finished_at = datetime.now(timezone.utc)
                    run.duration_ms = int((time.perf_counter() - timer) * 1000)
                    db.commit()
                    logger.warning("Marketplace collection failed", extra={"event": "collection_failed", "context": {"marketplace": collector.__class__.__name__, "error_code": exc.code, "retryable": exc.retryable}})
                    continue
                run.offers_found = len(offers)
                if offers:
                    run.marketplace = offers[0].marketplace
                run.status = "succeeded"
                run.finished_at = datetime.now(timezone.utc)
                run.duration_ms = int((time.perf_counter() - timer) * 1000)
                db.commit()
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
                    published_recently = bool(last_attempt_at and last_attempt_at >= datetime.now(timezone.utc) - cooldown)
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
                    run.offers_accepted += 1

                    should_publish = is_new or publication_count == 0
                    reference_price = last_published_price or (previous_price if publication_count == 0 else None)
                    if not should_publish and reference_price is not None and reference_price > offer.price:
                        price_drop = (reference_price - offer.price) / reference_price * 100
                        should_publish = price_drop >= settings.min_price_drop_percent and not published_recently
                    if not should_publish:
                        product.score_reasons = [*product.score_reasons, "republication_price_or_cooldown_rule"]
                        db.commit()
                        continue

                    # At least the configured cooldown must pass even if a price drop is large.
                    if publication_count and published_recently:
                        should_publish = False
                    if not should_publish:
                        product.score_reasons = [*product.score_reasons, "republication_cooldown_active"]
                        db.commit()
                        continue

                    channels = []
                    if settings.telegram_token and settings.telegram_chat_id:
                        channels.append("telegram")
                    if (settings.whatsapp_access_token and settings.whatsapp_phone_number_id and
                            settings.whatsapp_recipient and settings.whatsapp_template_name and
                            settings.whatsapp_recipient_opted_in):
                        channels.append("whatsapp")
                    if settings.instagram_access_token and settings.instagram_user_id and offer.image_url:
                        channels.append("instagram")
                    for channel in channels:
                        ChannelRepository.ensure(db, channel)
                        idempotency_key = f"{offer.marketplace}:{offer.external_id}:{channel}:{offer_record.id}"
                        if not PublicationRepository.exists_for_key(db, idempotency_key):
                            PublicationRepository.record(
                                db, product_id=product.id, offer_id=offer_record.id, channel=channel,
                                status="queued", idempotency_key=idempotency_key,
                            )
                    product.status = "queued" if channels else "approved"
                    if not channels:
                        product.score_reasons = [*product.score_reasons, "no_publication_channel_configured"]
                    queued += len(channels)
                    run.publications_queued += len(channels)
                    db.commit()
        return {"found": found, "accepted": accepted, "queued": queued}


def run_publication_cycle(batch_size: int = 25) -> dict:
    """Publish due rows with durable status and bounded exponential retries."""
    now = datetime.now(timezone.utc)
    sent = failed = skipped = 0
    with SessionLocal() as db:
        # A process restart must not strand a row in its in-flight state.
        stale_before = now - timedelta(minutes=10)
        db.execute(
            Publication.__table__.update()
            .where(Publication.status == "processing", Publication.last_attempt_at < stale_before)
            .values(status="retry", next_attempt_at=now, error="worker_interrupted")
        )
        db.commit()
        published_today = db.scalar(select(func.count()).select_from(Publication).where(
            Publication.status == "published", Publication.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0))) or 0
        queue_query = select(Publication).where(
            Publication.status.in_(["queued", "retry"]),
            (Publication.next_attempt_at.is_(None) | (Publication.next_attempt_at <= now)),
        ).order_by(Publication.created_at, Publication.id).limit(batch_size)
        if db.bind.dialect.name == "postgresql":
            queue_query = queue_query.with_for_update(skip_locked=True)
        rows = db.scalars(queue_query).all()
        for candidate in rows:
            if settings.max_posts_per_day and published_today >= settings.max_posts_per_day:
                skipped += 1
                break
            # Conditional claim is atomic on SQLite and protects the queue if
            # multiple worker processes race for the same row.
            claimed = db.execute(update(Publication).where(
                Publication.id == candidate.id,
                Publication.status.in_(["queued", "retry"]),
            ).values(status="processing", attempts=Publication.attempts + 1, last_attempt_at=now))
            if claimed.rowcount != 1:
                db.rollback()
                continue
            db.commit()
            row = db.get(Publication, candidate.id)
            if settings.max_posts_per_channel_per_day:
                channel_count = db.scalar(select(func.count()).select_from(Publication).where(
                    Publication.channel == row.channel, Publication.status == "published",
                    Publication.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0))) or 0
                if channel_count >= settings.max_posts_per_channel_per_day:
                    row.status = "retry"
                    row.next_attempt_at = now + timedelta(hours=1)
                    row.error = "channel_daily_limit"
                    db.commit()
                    skipped += 1
                    continue
            try:
                product = row.product
                offer = OfferRepository.get_by_id(db, row.offer_id) if row.offer_id else None
                if offer is None:
                    raise IntegrationError(row.channel, "offer_missing")
                max_increase = settings.pre_publish_max_price_increase_percent
                # product.price is refreshed on every collection; offer.price
                # is the immutable observation attached to this queued post.
                latest_price = db.scalar(select(Offer.price).where(Offer.product_id == product.id)
                                         .order_by(Offer.observed_at.desc(), Offer.id.desc()).limit(1))
                latest_observed_at = db.scalar(select(Offer.observed_at).where(Offer.product_id == product.id)
                                               .order_by(Offer.observed_at.desc(), Offer.id.desc()).limit(1))
                if latest_observed_at and latest_observed_at.tzinfo is None:
                    latest_observed_at = latest_observed_at.replace(tzinfo=timezone.utc)
                price_stale = latest_observed_at is None or latest_observed_at < now - timedelta(hours=settings.max_price_age_hours)
                price_increased = latest_price is not None and latest_price > offer.price * (1 + max_increase / 100)
                if price_stale or price_increased:
                    row.status = "cancelled"
                    row.error = "price_stale_before_publish" if price_stale else "price_increased_before_publish"
                    product.status = "approved"
                    db.commit()
                    skipped += 1
                    continue
                from app.collectors.base import Offer as CollectedOffer
                content_offer = CollectedOffer(product.marketplace, product.external_id, product.title,
                    offer.price, product.image_url, product.affiliate_url, offer.availability)
                caption = build_caption(content_offer, row.channel)
                if row.channel == "telegram":
                    row.external_message_id = publish_photo(product.image_url, caption)
                elif row.channel == "whatsapp":
                    row.external_message_id = publish_whatsapp(caption)
                elif row.channel == "instagram":
                    row.external_message_id = publish_instagram(product.image_url, caption)
                else:
                    raise IntegrationError(row.channel, "unsupported_channel")
                row.status = "published"
                row.error = None
                product.status = "published"
                sent += 1
                published_today += 1
            except IntegrationError as exc:
                row.error = exc.code
                if exc.retryable and row.attempts < 5:
                    row.status = "retry"
                    row.next_attempt_at = now + timedelta(minutes=min(60, 2 ** row.attempts * 2))
                else:
                    row.status = "failed"
                    row.product.status = "publication_failed"
                    failed += 1
                logger.warning("Publication attempt failed", extra={"event": "publication_failed", "context": {
                    "publication_id": row.id, "channel": row.channel, "error_code": exc.code,
                    "attempt": row.attempts, "retryable": exc.retryable}})
            db.commit()
    return {"published": sent, "failed": failed, "deferred": skipped}
