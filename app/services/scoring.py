"""Deterministic, evidence-based offer evaluation."""

import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.collectors.base import Offer
from app.config import settings


@dataclass(frozen=True)
class OfferEvaluation:
    score: int
    approved: bool
    breakdown: dict[str, int]
    reasons: list[str]


def _valid_https_url(value: str | None) -> bool:
    if not value:
        return False
    try:
        parsed = urlsplit(value.strip())
        return parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


def _tokens(value: str) -> set[str]:
    # Sem acento na comparação: "mecânico" no anúncio precisa casar com "mecanico" da busca.
    folded = unicodedata.normalize("NFKD", value.casefold())
    folded = "".join(char for char in folded if not unicodedata.combining(char))
    return set(re.findall(r"[\w]+", folded))


def evaluate_offer(
    offer: Offer,
    *,
    keyword: str,
    peer_prices: list[float],
    historical_prices: list[float],
    publication_count: int,
    published_recently: bool,
) -> OfferEvaluation:
    """Score only signals available in this search batch and stored observations."""
    weights = {
        "price_competitiveness": settings.score_weight_price_competitiveness,
        "price_history": settings.score_weight_price_history,
        "relevance": settings.score_weight_relevance,
        "data_quality": settings.score_weight_data_quality,
        "availability": settings.score_weight_availability,
        "publication_history": settings.score_weight_publication_history,
    }
    reasons: list[str] = []
    hard_reject = False
    title_valid = bool(offer.title and len(offer.title.strip()) >= 8)
    price_valid = offer.price > 0
    link_valid = _valid_https_url(offer.affiliate_url)
    if not title_valid:
        reasons.append("title_missing_or_too_short")
        hard_reject = True
    if not price_valid:
        reasons.append("price_missing_or_invalid")
        hard_reject = True
    if not link_valid:
        reasons.append("affiliate_link_invalid")
        hard_reject = True

    valid_peers = [price for price in peer_prices if price > 0]
    if price_valid and len(valid_peers) >= 2:
        competitiveness_ratio = sum(price >= offer.price for price in valid_peers) / len(valid_peers)
        price_competitiveness = round(weights["price_competitiveness"] * competitiveness_ratio)
    else:
        price_competitiveness = 0
        reasons.append("price_comparison_unavailable")

    valid_history = [price for price in historical_prices if price > 0]
    history_ratio = min(len(valid_history) / 5, 1)
    price_history = round(weights["price_history"] * history_ratio)
    if not valid_history:
        reasons.append("price_history_insufficient")

    keyword_tokens = _tokens(keyword)
    title_tokens = _tokens(offer.title)
    relevance_ratio = len(keyword_tokens & title_tokens) / len(keyword_tokens) if keyword_tokens else 0
    relevance = round(weights["relevance"] * relevance_ratio)
    if keyword_tokens and relevance_ratio == 0:
        reasons.append("keyword_not_found_in_title")

    data_quality_ratio = (
        (0.4 if title_valid else 0)
        + (0.3 if price_valid else 0)
        + (0.15 if offer.image_url and _valid_https_url(offer.image_url) else 0)
        + (0.15 if link_valid else 0)
    )
    data_quality = round(weights["data_quality"] * data_quality_ratio)

    availability = weights["availability"] if offer.availability == "available" else 0
    if offer.availability is None:
        reasons.append("availability_unverified")
    elif offer.availability != "available":
        reasons.append("offer_unavailable")

    if published_recently:
        publication_history = 0
        reasons.append("publication_cooldown_active")
        hard_reject = True
    else:
        publication_history = weights["publication_history"] if publication_count == 0 else round(weights["publication_history"] / 2)

    breakdown = {
        "price_competitiveness": price_competitiveness,
        "price_history": price_history,
        "relevance": relevance,
        "data_quality": data_quality,
        "availability": availability,
        "publication_history": publication_history,
    }
    score = max(0, min(100, sum(breakdown.values())))
    if score < settings.min_offer_score:
        reasons.append("score_below_threshold")
    approved = score >= settings.min_offer_score and not hard_reject
    if approved:
        reasons.append("score_meets_threshold")
    return OfferEvaluation(score=score, approved=approved, breakdown=breakdown, reasons=reasons)


def score_offer(title: str, price: float, image_url: str | None, affiliate_url: str) -> int:
    """Backward-compatible score accessor for callers without evaluation context."""
    offer = Offer("unknown", "unknown", title, price, image_url, affiliate_url)
    return evaluate_offer(
        offer,
        keyword="",
        peer_prices=[],
        historical_prices=[],
        publication_count=0,
        published_recently=False,
    ).score
