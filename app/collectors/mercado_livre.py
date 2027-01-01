"""Mercado Livre listing search through the official developer API.

Uses an application token (client credentials), so no seller login is needed.
Two points are not confirmed by Mercado Livre's public documentation and must
be validated with the real account before enabling publication: whether the
application may call the search resource (many apps get HTTP 403) and whether
the ``matt_*`` link parameters credit the affiliate account.
"""

import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import requests

from app.collectors.base import Offer
from app.config import settings
from app.core.errors import IntegrationError

logger = logging.getLogger(__name__)
API_BASE = "https://api.mercadolibre.com"
SEARCH_URL = f"{API_BASE}/sites/MLB/search"
TOKEN_URL = f"{API_BASE}/oauth/token"
PERMALINK_DOMAIN = "mercadolivre.com.br"
MAX_ATTEMPTS = 3
MAX_LIMIT = 50


def build_affiliate_url(permalink: str, tool_id: str) -> str | None:
    """Add affiliate parameters to a listing URL, or None if it is not one."""
    parsed = urlsplit(permalink)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == PERMALINK_DOMAIN or host.endswith(f".{PERMALINK_DOMAIN}")):
        return None
    affiliate = {
        "matt_tool": tool_id,
        "matt_word": "",
        "matt_source": "google",
        "matt_campaign": "ML-BOT",
    }
    query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
             if key not in affiliate]
    query.extend(affiliate.items())
    # The fragment holds only on-page tracking and would hide the parameters.
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), ""))


class MercadoLivreCollector:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self._access_token: str | None = None
        self._token_expires_at = datetime.min.replace(tzinfo=timezone.utc)

    def search(self, keyword: str, *, category: str | None = None,
               sort: str | None = None, limit: int = MAX_LIMIT) -> list[Offer]:
        """Search active listings. ``sort=None`` keeps the API's relevance order."""
        if not all((settings.ml_client_id, settings.ml_client_secret, settings.ml_affiliate_tool_id)):
            return []
        if not keyword.strip():
            return []

        params = {"q": keyword.strip(), "limit": min(max(limit, 1), MAX_LIMIT)}
        if category:
            params["category"] = category
        if sort:
            params["sort"] = sort

        response = self._authorized_search(params)
        if response.status_code == 401:
            # The token can be revoked before its stated expiry; renew it once.
            self._access_token = None
            response = self._authorized_search(params)
        payload = self._json(response, "search")
        results = payload.get("results")
        if not isinstance(results, list):
            raise IntegrationError("mercado_livre", "search")

        offers = []
        for item in results:
            try:
                offer = self._to_offer(item)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
            if offer is not None:
                offers.append(offer)
        return offers

    @staticmethod
    def _to_offer(item: dict) -> Offer | None:
        item_id = str(item["id"] or "")
        title = str(item["title"] or "").strip()
        price = float(item["price"])
        affiliate_url = build_affiliate_url(item["permalink"], settings.ml_affiliate_tool_id)
        if (not item_id or not title or price <= 0 or not affiliate_url
                or item.get("currency_id", "BRL") != "BRL"):
            return None

        image_url = item.get("thumbnail") or None
        if image_url and image_url.startswith("http://"):
            # The API returns http thumbnails; the same image is served by https.
            image_url = "https://" + image_url.removeprefix("http://")
        original_price = item.get("original_price")
        sold_quantity = item.get("sold_quantity")
        available_quantity = item.get("available_quantity")
        availability = None
        if available_quantity is not None:
            availability = "available" if int(available_quantity) > 0 else "unavailable"
        return Offer(
            marketplace="mercado_livre",
            external_id=item_id,
            title=title[:500],
            price=price,
            image_url=image_url,
            affiliate_url=affiliate_url,
            availability=availability,
            original_price=float(original_price) if original_price is not None else None,
            sold_quantity=int(sold_quantity) if sold_quantity is not None else None,
        )

    def _authorized_search(self, params: dict) -> requests.Response:
        headers = {"Authorization": f"Bearer {self._get_access_token()}"}
        return self._request("GET", SEARCH_URL, "search", params=params, headers=headers)

    def _get_access_token(self) -> str:
        now = datetime.now(timezone.utc)
        if self._access_token and now < self._token_expires_at:
            return self._access_token
        response = self._request("POST", TOKEN_URL, "authentication", headers={"Accept": "application/json"}, data={
            "grant_type": "client_credentials",
            "client_id": settings.ml_client_id,
            "client_secret": settings.ml_client_secret,
        })
        payload = self._json(response, "authentication")
        try:
            token = payload["access_token"]
            expires_in = max(int(payload.get("expires_in", 21600)), 120)
        except (KeyError, TypeError, ValueError) as exc:
            raise IntegrationError("mercado_livre", "authentication") from exc
        if not isinstance(token, str) or not token:
            raise IntegrationError("mercado_livre", "authentication")
        self._access_token = token
        self._token_expires_at = now + timedelta(seconds=expires_in - 60)
        return token

    def _request(self, method: str, url: str, operation: str, **kwargs) -> requests.Response:
        """Send a request, retrying network errors, 429 and 5xx a few times."""
        for attempt in range(MAX_ATTEMPTS):
            last_attempt = attempt + 1 == MAX_ATTEMPTS
            delay = 0.25 * (2**attempt)
            try:
                response = self.session.request(method, url, timeout=20, **kwargs)
            except requests.RequestException as exc:
                if last_attempt:
                    raise IntegrationError("mercado_livre", operation, retryable=True) from exc
            else:
                if last_attempt or not (response.status_code == 429 or response.status_code >= 500):
                    return response
                try:
                    delay = min(max(float(response.headers.get("Retry-After", "")), 0), 5)
                except ValueError:
                    pass
            time.sleep(delay)
        raise AssertionError("unreachable")

    @staticmethod
    def _json(response: requests.Response, operation: str) -> dict:
        status = response.status_code
        if status == 403 and operation == "search":
            logger.warning(
                "Mercado Livre denied this application access to listing search",
                extra={"event": "collection_forbidden", "context": {"marketplace": "mercado_livre", "status": status}},
            )
            raise IntegrationError("mercado_livre", "search", code="mercado_livre_search_forbidden")
        if status != 200:
            raise IntegrationError("mercado_livre", operation, retryable=status == 429 or status >= 500)
        try:
            payload = response.json()
        except ValueError as exc:
            raise IntegrationError("mercado_livre", operation) from exc
        if not isinstance(payload, dict):
            raise IntegrationError("mercado_livre", operation)
        return payload
