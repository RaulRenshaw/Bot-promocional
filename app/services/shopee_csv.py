"""Validate and rank a Shopee CSV without scraping or live API access."""

import csv
from bisect import bisect_left
import hashlib
import io
import re
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import TextIO
from urllib.parse import urlsplit

from sqlalchemy.orm import Session

from app.collectors.base import Offer as CollectedOffer
from app.config import settings
from app.core.errors import IntegrationError
from app.models import CollectionRun
from app.repositories.catalog import ChannelRepository, MarketplaceRepository, ProductRepository
from app.repositories.offers import OfferRepository
from app.repositories.publications import PublicationRepository

MAX_CSV_ROWS = 100_000
MAX_CSV_BYTES = 250 * 1024 * 1024
MAX_ROW_ERRORS = 25


@dataclass(frozen=True)
class CsvCandidate:
    offer: CollectedOffer
    category: str
    score: int
    reasons: list[str]


class InvalidShopeeCsv(ValueError):
    pass


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.strip().casefold())


def _find(headers: dict[str, str], *names: str) -> str | None:
    return next((headers[_norm(name)] for name in names if _norm(name) in headers), None)


def _parse_price(value: str) -> float:
    text = re.sub(r"[^0-9,.\-]", "", value.strip())
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    price = float(text)
    if not math.isfinite(price) or price <= 0:
        raise ValueError("preço deve ser maior que zero")
    return price


def _valid_shopee_url(value: str) -> bool:
    parsed = urlsplit(value.strip())
    host = (parsed.hostname or "").lower().rstrip(".")
    return parsed.scheme == "https" and (
        host == "shopee.com.br" or host.endswith(".shopee.com.br")
        or host == "shope.ee" or host.endswith(".shope.ee")
    )


def _external_id(row: dict, url: str, item_col: str | None, shop_col: str | None,
                 product_url_col: str | None) -> str:
    item_id = (row.get(item_col) or "").strip() if item_col else ""
    shop_id = (row.get(shop_col) or "").strip() if shop_col else ""
    product_url = (row.get(product_url_col) or "").strip() if product_url_col else ""
    for candidate_url in (product_url, url):
        parts = [part for part in urlsplit(candidate_url).path.split("/") if part]
        if len(parts) >= 3 and parts[-3] == "product":
            shop_id = shop_id or parts[-2]
            item_id = item_id or parts[-1]
            break
    if item_id:
        return f"{shop_id}:{item_id}" if shop_id else item_id
    return "csv-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:40]


def parse_shopee_csv(csv_text: str | TextIO, min_score: int) -> tuple[list[CsvCandidate], dict]:
    source = io.StringIO(csv_text, newline="") if isinstance(csv_text, str) else csv_text
    reader = csv.DictReader(source)
    if not reader.fieldnames:
        raise InvalidShopeeCsv("O CSV está vazio ou não tem cabeçalho.")
    headers = {_norm(header): header for header in reader.fieldnames if header}
    title_col = _find(headers, "title", "product_name", "productname", "nome", "produto")
    price_col = _find(headers, "sale_price", "saleprice", "price_min", "pricemin", "price", "preco", "valor")
    url_col = _find(headers, "product_short link", "product_short_link", "productshortlink", "affiliate_url", "offer_link", "offerlink", "link", "url")
    image_col = _find(headers, "image_url", "imageurl", "image_link", "imagelink", "imagem", "image")
    item_col = _find(headers, "item_id", "itemid", "product_id", "productid")
    shop_col = _find(headers, "shop_id", "shopid", "seller_id", "sellerid")
    product_url_col = _find(headers, "product_link", "productlink")
    category_col = _find(headers, "category", "categoria", "global_category3", "globalcategory3", "group", "grupo")
    missing = [name for name, column in (("title", title_col), ("price", price_col),
                                          ("affiliate_url", url_col)) if not column]
    if missing:
        raise InvalidShopeeCsv("Colunas obrigatórias ausentes: " + ", ".join(missing) +
                               ". Baixe o modelo CSV no dashboard.")

    by_id: dict[str, tuple[CollectedOffer, str]] = {}
    errors: list[dict] = []
    input_rows = duplicates = 0
    for line_no, row in enumerate(reader, start=2):
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue
        input_rows += 1
        if input_rows > MAX_CSV_ROWS:
            raise InvalidShopeeCsv(f"O limite é {MAX_CSV_ROWS:,} linhas de produtos por arquivo.")
        try:
            title = (row.get(title_col) or "").strip()[:500]
            url = (row.get(url_col) or "").strip()
            if len(title) < 3:
                raise ValueError("título vazio ou curto")
            if not _valid_shopee_url(url):
                raise ValueError("link deve ser HTTPS e pertencer à Shopee")
            price = _parse_price(row.get(price_col) or "")
            image = (row.get(image_col) or "").strip() if image_col else ""
            if image:
                parsed_image = urlsplit(image)
                if parsed_image.scheme != "https" or not parsed_image.hostname:
                    image = ""
            external_id = _external_id(row, url, item_col, shop_col, product_url_col)
            category = (row.get(category_col) or "").strip().casefold() if category_col else ""
            offer = CollectedOffer("shopee", external_id, title, price, image or None, url)
            previous = by_id.get(external_id)
            if previous:
                duplicates += 1
                if price < previous[0].price:
                    by_id[external_id] = (offer, category)
            else:
                by_id[external_id] = (offer, category)
        except (TypeError, ValueError) as exc:
            if len(errors) < MAX_ROW_ERRORS:
                errors.append({"line": line_no, "reason": str(exc)[:160]})

    values = list(by_id.values())
    peers: dict[str, list[float]] = {}
    for offer, category in values:
        peers.setdefault(category or "__all__", []).append(offer.price)
    for prices in peers.values():
        prices.sort()
    candidates = []
    for offer, category in values:
        weights = {
            "price_competitiveness": settings.score_weight_price_competitiveness,
            "relevance": settings.score_weight_relevance,
            "data_quality": settings.score_weight_data_quality,
            "publication_history": settings.score_weight_publication_history,
        }
        group_prices = peers[category or "__all__"]
        peer_ratio = (len(group_prices) - bisect_left(group_prices, offer.price)) / len(group_prices)
        price_score = round(weights["price_competitiveness"] * peer_ratio)
        tokens = set(re.findall(r"[\w]+", category.casefold()))
        title_tokens = set(re.findall(r"[\w]+", offer.title.casefold()))
        relevance_ratio = len(tokens & title_tokens) / len(tokens) if tokens else 0
        relevance_score = round(weights["relevance"] * relevance_ratio)
        parsed_image = urlsplit(offer.image_url) if offer.image_url else None
        image_valid = bool(parsed_image and parsed_image.scheme == "https" and parsed_image.hostname)
        quality_ratio = 0.4 + 0.3 + (0.15 if image_valid else 0) + 0.15
        quality_score = round(weights["data_quality"] * quality_ratio)
        score = price_score + relevance_score + quality_score + weights["publication_history"]
        reasons = ["csv_peer_price_comparison", "price_history_insufficient", "availability_unverified"]
        if tokens and relevance_ratio == 0:
            reasons.append("keyword_not_found_in_title")
        reasons.append("csv_score_meets_threshold" if score >= min_score else "csv_score_below_threshold")
        candidates.append(CsvCandidate(offer, category, score, reasons))
    candidates.sort(key=lambda item: (-item.score, item.offer.price, item.offer.title.casefold()))
    return candidates, {"input_rows": input_rows, "unique_rows": len(by_id),
                        "duplicate_rows": duplicates, "invalid_rows": input_rows - len(by_id) - duplicates,
                        "row_errors": errors, "min_score": min_score}


def queue_best_csv_offers(session: Session, candidates: list[CsvCandidate], max_products: int,
                          min_score: int) -> dict:
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise IntegrationError("telegram", "configuration")
    now = datetime.now(timezone.utc)
    cooldown = timedelta(hours=settings.min_republication_interval_hours)
    queued = []
    MarketplaceRepository.ensure(session, "shopee")
    ChannelRepository.ensure(session, "telegram")
    examined = 0
    for item in candidates:
        if item.score < min_score:
            continue
        if len(queued) >= max_products:
            break
        examined += 1
        if examined > max_products * 20:
            break
        offer = item.offer
        product = ProductRepository.get_by_external_id(session, "shopee", offer.external_id)
        is_new = product is None
        count = PublicationRepository.count_for_product(session, product.id) if product else 0
        last_attempt = PublicationRepository.last_attempt_at(session, product.id) if product else None
        if last_attempt and last_attempt.tzinfo is None:
            last_attempt = last_attempt.replace(tzinfo=timezone.utc)
        recent = bool(last_attempt and last_attempt >= now - cooldown)
        can_republish = is_new or count == 0
        reference_price = (PublicationRepository.last_published_price(session, product.id) or product.price) if product else None
        if not can_republish and not recent and reference_price and reference_price > offer.price:
            drop = (reference_price - offer.price) / reference_price * 100
            can_republish = drop >= settings.min_price_drop_percent
        if not can_republish or recent:
            continue
        if product is None:
            product = ProductRepository.add(
                session, marketplace="shopee", external_id=offer.external_id,
                title=offer.title, price=offer.price, image_url=offer.image_url,
                affiliate_url=offer.affiliate_url, score=item.score, status="queued",
            )
        product.title, product.price = offer.title, offer.price
        product.image_url, product.affiliate_url = offer.image_url, offer.affiliate_url
        product.score, product.score_reasons, product.status = item.score, item.reasons, "queued"
        recorded = OfferRepository.record_observation(session, product, offer)
        key = f"dashboard-shopee-csv:{offer.external_id}:telegram:{recorded.id}"
        if not PublicationRepository.exists_for_key(session, key):
            PublicationRepository.record(session, product_id=product.id, offer_id=recorded.id,
                                         channel="telegram", status="queued", idempotency_key=key)
            queued.append({"title": offer.title, "price": offer.price,
                           "score": item.score, "affiliate_url": offer.affiliate_url})
    accepted = sum(item.score >= min_score for item in candidates)
    session.add(CollectionRun(marketplace="shopee", keyword="dashboard_csv_import", status="succeeded",
                              offers_found=len(candidates), offers_accepted=accepted,
                              publications_queued=len(queued), started_at=now,
                              finished_at=datetime.now(timezone.utc)))
    session.commit()
    return {"found": len(candidates), "approved": accepted, "queued": len(queued), "offers": queued}
