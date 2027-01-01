"""Queue the best offers from an operator supplied Shopee search URL."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from sqlalchemy.orm import Session

from app.collectors.base import Offer as CollectedOffer
from app.collectors.shopee import ShopeeCollector
from app.config import settings
from app.core.errors import IntegrationError
from app.models import CollectionRun
from app.repositories.catalog import ChannelRepository, MarketplaceRepository, ProductRepository
from app.repositories.offers import OfferRepository
from app.repositories.publications import PublicationRepository
from app.services.scoring import evaluate_offer


class InvalidShopeeSearchUrl(ValueError):
    pass


@dataclass(frozen=True)
class RankedOffer:
    offer: CollectedOffer
    score: int
    approved: bool
    reasons: list[str]
    is_new: bool
    can_republish: bool


def keyword_from_search_url(search_url: str) -> str:
    parsed = urlsplit(search_url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not (
        host == "shopee.com.br" or host.endswith(".shopee.com.br")
        or host == "shope.ee" or host.endswith(".shope.ee")
    ):
        raise InvalidShopeeSearchUrl("Use um link HTTPS de busca da Shopee.")
    keyword = (parse_qs(parsed.query).get("keyword") or [""])[0].strip()
    if not keyword:
        raise InvalidShopeeSearchUrl("O link precisa ser uma busca da Shopee com o parâmetro keyword.")
    if len(keyword) > 200:
        raise InvalidShopeeSearchUrl("O termo da busca deve ter até 200 caracteres.")
    return keyword


def queue_best_shopee_offers(session: Session, keyword: str, max_products: int) -> dict:
    if not settings.shopee_app_id or not settings.shopee_secret:
        raise IntegrationError("shopee", "configuration")
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise IntegrationError("telegram", "configuration")

    offers = ShopeeCollector().search(keyword)
    peer_prices = [offer.price for offer in offers if offer.price > 0]
    now = datetime.now(timezone.utc)
    cooldown = timedelta(hours=settings.min_republication_interval_hours)
    ranked: list[RankedOffer] = []

    for offer in offers:
        product = ProductRepository.get_by_external_id(session, offer.marketplace, offer.external_id)
        is_new = product is None
        history = OfferRepository.recent_prices(session, product.id) if product else []
        publications = PublicationRepository.count_for_product(session, product.id) if product else 0
        last_price = PublicationRepository.last_published_price(session, product.id) if product else None
        last_attempt = PublicationRepository.last_attempt_at(session, product.id) if product else None
        if last_attempt and last_attempt.tzinfo is None:
            last_attempt = last_attempt.replace(tzinfo=timezone.utc)
        recent = bool(last_attempt and last_attempt >= now - cooldown)
        evaluation = evaluate_offer(
            offer, keyword=keyword, peer_prices=peer_prices, historical_prices=history,
            publication_count=publications, published_recently=recent,
        )
        can_republish = is_new or publications == 0
        reference_price = last_price or (product.price if product and publications == 0 else None)
        if not can_republish and reference_price and reference_price > offer.price and not recent:
            drop_percent = (reference_price - offer.price) / reference_price * 100
            can_republish = drop_percent >= settings.min_price_drop_percent
        ranked.append(RankedOffer(offer, evaluation.score, evaluation.approved,
                                  list(evaluation.reasons), is_new, can_republish))

    selected = sorted(
        (item for item in ranked if item.approved and item.can_republish),
        key=lambda item: (-item.score, item.offer.price, item.offer.title.casefold()),
    )[:max_products]
    selected_ids = {item.offer.external_id for item in selected}
    queued = 0
    selected_results = []

    for item in ranked:
        offer = item.offer
        MarketplaceRepository.ensure(session, "shopee")
        product = ProductRepository.get_by_external_id(session, "shopee", offer.external_id)
        if product is None:
            product = ProductRepository.add(
                session, marketplace="shopee", external_id=offer.external_id,
                title=offer.title, price=offer.price, image_url=offer.image_url,
                affiliate_url=offer.affiliate_url, score=item.score,
                status="approved" if item.approved else "rejected",
            )
        product.title = offer.title[:500]
        product.price = offer.price
        product.image_url = offer.image_url
        product.affiliate_url = offer.affiliate_url
        product.score = item.score
        product.status = "approved" if item.approved else "rejected"
        product.score_reasons = item.reasons
        offer_record = OfferRepository.record_observation(session, product, offer)

        if offer.external_id not in selected_ids:
            continue
        ChannelRepository.ensure(session, "telegram")
        key = f"dashboard-shopee:{offer.external_id}:telegram:{offer_record.id}"
        if not PublicationRepository.exists_for_key(session, key):
            PublicationRepository.record(
                session, product_id=product.id, offer_id=offer_record.id,
                channel="telegram", status="queued", idempotency_key=key,
            )
            queued += 1
        product.status = "queued"
        selected_results.append({"title": offer.title, "price": offer.price, "score": item.score,
                                 "affiliate_url": offer.affiliate_url})

    run = CollectionRun(
        marketplace="shopee", keyword=keyword, status="succeeded",
        offers_found=len(offers), offers_accepted=sum(1 for item in ranked if item.approved),
        publications_queued=queued, started_at=now, finished_at=datetime.now(timezone.utc),
    )
    session.add(run)
    session.commit()
    return {"keyword": keyword, "found": len(offers),
            "approved": sum(1 for item in ranked if item.approved),
            "queued": queued, "offers": selected_results}
