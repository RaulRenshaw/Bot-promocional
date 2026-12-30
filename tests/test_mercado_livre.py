from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from app.collectors import mercado_livre
from app.collectors.mercado_livre import SEARCH_URL, TOKEN_URL, MercadoLivreCollector, build_affiliate_url
from app.config import settings
from app.core.errors import IntegrationError
from app.services.scoring import evaluate_offer

ITEM = {
    "id": "MLB123",
    "title": "Fone Bluetooth Premium",
    "price": 99.9,
    "original_price": 149.9,
    "currency_id": "BRL",
    "sold_quantity": 500,
    "available_quantity": 50,
    "thumbnail": "http://http2.mlstatic.com/D_123-I.jpg",
    "permalink": "https://produto.mercadolivre.com.br/MLB-123-fone-_JM",
}


class FakeResponse:
    def __init__(self, status_code=200, payload=None, headers=None):
        self.status_code = status_code
        self.payload = payload
        self.headers = headers or {}

    def json(self):
        if self.payload is None:
            raise ValueError("no json")
        return self.payload


class FakeSession:
    """Replays queued responses per URL, so no test touches the network."""

    def __init__(self, search, token=None):
        self.queues = {SEARCH_URL: list(search), TOKEN_URL: list(token or [])}
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if url == TOKEN_URL and not self.queues[url]:
            number = len(self.to(TOKEN_URL))
            return FakeResponse(payload={"access_token": f"token-{number}", "expires_in": 21600})
        result = self.queues[url].pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    def to(self, url):
        return [call for call in self.calls if call[1] == url]


def results(*items):
    return FakeResponse(payload={"results": list(items)})


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(settings, "ml_client_id", "test-id")
    monkeypatch.setattr(settings, "ml_client_secret", "test-secret")
    monkeypatch.setattr(settings, "ml_affiliate_tool_id", "12345")
    monkeypatch.setattr(mercado_livre.time, "sleep", lambda _: None)


def test_maps_listing_and_authenticates():
    session = FakeSession([results(ITEM)])
    [offer] = MercadoLivreCollector(session).search(" fone ", category="MLB1000", sort="price_asc", limit=10)

    assert (offer.marketplace, offer.external_id, offer.title) == ("mercado_livre", "MLB123", ITEM["title"])
    assert (offer.price, offer.original_price, offer.sold_quantity) == (99.9, 149.9, 500)
    assert offer.availability == "available"
    assert offer.image_url == "https://http2.mlstatic.com/D_123-I.jpg"

    [(method, _, token_call)] = session.to(TOKEN_URL)
    assert method == "POST"
    assert token_call["data"] == {
        "grant_type": "client_credentials", "client_id": "test-id", "client_secret": "test-secret"}
    [(method, _, search_call)] = session.to(SEARCH_URL)
    assert method == "GET"
    assert search_call["params"] == {"q": "fone", "limit": 10, "category": "MLB1000", "sort": "price_asc"}
    assert search_call["headers"] == {"Authorization": "Bearer token-1"}


def test_offer_reaches_the_score_threshold():
    offers = MercadoLivreCollector(FakeSession([results(ITEM, {**ITEM, "id": "MLB2", "price": 120})])).search("fone")
    evaluation = evaluate_offer(offers[0], keyword="fone", peer_prices=[o.price for o in offers],
                                historical_prices=[], publication_count=0, published_recently=False)
    assert evaluation.approved


def test_affiliate_url_keeps_query_and_replaces_affiliate_parameters():
    url = build_affiliate_url("https://www.mercadolivre.com.br/p/MLB1?variation=7&matt_tool=other#position=1", "12345")
    assert url == ("https://www.mercadolivre.com.br/p/MLB1?variation=7&matt_tool=12345"
                   "&matt_word=&matt_source=google&matt_campaign=ML-BOT")
    assert parse_qs(urlsplit(url).query)["matt_tool"] == ["12345"]


@pytest.mark.parametrize("permalink", [
    "http://www.mercadolivre.com.br/p/MLB1",
    "https://mercadolivre.com.br.example.com/p/MLB1",
    "https://notmercadolivre.com.br/p/MLB1",
])
def test_affiliate_url_rejects_other_hosts(permalink):
    assert build_affiliate_url(permalink, "12345") is None


def test_skips_invalid_items_and_accepts_missing_optional_fields():
    minimal = {key: ITEM[key] for key in ("id", "title", "price", "permalink")}
    bad = [{**ITEM, "price": None}, {**ITEM, "price": 0}, {**ITEM, "permalink": None},
           {**ITEM, "title": None}, {**ITEM, "currency_id": "USD"}, {}, None]
    [offer] = MercadoLivreCollector(FakeSession([results(*bad, minimal)])).search("fone")
    assert (offer.original_price, offer.sold_quantity, offer.availability, offer.image_url) == (None,) * 4


@pytest.mark.parametrize("name", ["ml_client_id", "ml_client_secret", "ml_affiliate_tool_id"])
def test_missing_setting_disables_search(monkeypatch, name):
    monkeypatch.setattr(settings, name, "")
    session = FakeSession([])
    assert MercadoLivreCollector(session).search("fone") == []
    assert session.calls == []


def test_token_is_reused_and_renewed_after_401():
    session = FakeSession([results(), results(), FakeResponse(401), results(ITEM)])
    collector = MercadoLivreCollector(session)
    collector.search("a")
    collector.search("b")
    assert len(session.to(TOKEN_URL)) == 1
    assert len(collector.search("c")) == 1
    assert len(session.to(TOKEN_URL)) == 2
    assert session.calls[-1][2]["headers"] == {"Authorization": "Bearer token-2"}


def test_forbidden_search_has_its_own_code_and_is_not_retried():
    session = FakeSession([FakeResponse(403)])
    with pytest.raises(IntegrationError) as error:
        MercadoLivreCollector(session).search("fone")
    assert error.value.code == "mercado_livre_search_forbidden"
    assert error.value.retryable is False
    assert len(session.to(SEARCH_URL)) == 1


def test_temporary_failures_are_retried():
    session = FakeSession([requests.ConnectionError(), FakeResponse(429, headers={"Retry-After": "1"}), results(ITEM)])
    assert len(MercadoLivreCollector(session).search("fone")) == 1


@pytest.mark.parametrize("failure", [FakeResponse(503), requests.Timeout()])
def test_persistent_failure_is_retryable(failure):
    with pytest.raises(IntegrationError) as error:
        MercadoLivreCollector(FakeSession([failure] * 3)).search("fone")
    assert error.value.retryable is True


@pytest.mark.parametrize("token", [FakeResponse(400, {"error": "invalid_client"}), FakeResponse(payload={}), FakeResponse()])
def test_authentication_failure_does_not_search_or_leak_secret(token):
    session = FakeSession([], token=[token])
    with pytest.raises(IntegrationError) as error:
        MercadoLivreCollector(session).search("fone")
    assert error.value.operation == "authentication"
    assert "test-secret" not in str(error.value)
    assert session.to(SEARCH_URL) == []


@pytest.mark.parametrize("response", [FakeResponse(), FakeResponse(payload=[]), FakeResponse(payload={"results": None})])
def test_malformed_search_response(response):
    with pytest.raises(IntegrationError):
        MercadoLivreCollector(FakeSession([response])).search("fone")
