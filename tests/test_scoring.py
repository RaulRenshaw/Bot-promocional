from app.collectors.base import Offer
from app.services.scoring import evaluate_offer


def test_offer_score_is_explainable_and_bounded():
    result = evaluate_offer(
        Offer("shopee", "1", "Fone bluetooth premium", 100, "https://img.example/item.jpg", "https://shopee.com.br/item"),
        keyword="fone bluetooth", peer_prices=[100, 120, 130], historical_prices=[100, 110, 120, 130, 140],
        publication_count=0, published_recently=False,
    )
    assert 0 <= result.score <= 100
    assert sum(result.breakdown.values()) == result.score
    assert "score_meets_threshold" in result.reasons


def test_invalid_affiliate_link_is_rejected():
    result = evaluate_offer(
        Offer("x", "1", "Produto de teste bom", 10, None, "http://example.com/item"),
        keyword="produto", peer_prices=[], historical_prices=[], publication_count=0, published_recently=False,
    )
    assert result.approved is False
    assert "affiliate_link_invalid" in result.reasons
