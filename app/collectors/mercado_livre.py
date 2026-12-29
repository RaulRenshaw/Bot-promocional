"""Public Mercado Livre catalog search.

Search results are catalog data, not affiliate links. The Mercado Livre
developer documentation currently says affiliate APIs are unavailable, so
offers are returned only when an authorized affiliate URL is explicitly
configured by the operator.
"""

import logging
import time
from urllib.parse import quote

import requests

from app.collectors.base import Offer
from app.config import settings
from app.core.errors import IntegrationError

logger = logging.getLogger(__name__)
API_URL = "https://api.mercadolibre.com/sites/MLB/search"
MAX_ATTEMPTS = 3


class MercadoLivreCollector:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()

    def search(self, keyword: str) -> list[Offer]:
        """Search public listings; never treat a normal item URL as affiliate."""
        if not keyword.strip():
            return []

        payload = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                response = self.session.get(
                    API_URL,
                    params={"q": keyword.strip(), "limit": 50},
                    timeout=20,
                )
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt + 1 < MAX_ATTEMPTS:
                        retry_after = response.headers.get("Retry-After", "")
                        try:
                            delay = min(max(float(retry_after), 0), 5)
                        except ValueError:
                            delay = 0.25 * (2**attempt)
                        time.sleep(delay)
                        continue
                response.raise_for_status()
                payload = response.json()
                break
            except (requests.RequestException, ValueError) as exc:
                retryable = isinstance(exc, requests.RequestException) and (
                    not isinstance(exc, requests.HTTPError)
                    or exc.response is None
                    or exc.response.status_code == 429
                    or exc.response.status_code >= 500
                )
                if retryable and attempt + 1 < MAX_ATTEMPTS:
                    time.sleep(0.25 * (2**attempt))
                    continue
                logger.warning(
                    "Mercado Livre search failed",
                    extra={"event": "collection_failed", "context": {"marketplace": "mercado_livre", "attempt": attempt + 1}},
                )
                raise IntegrationError("mercado_livre", "search", retryable=retryable) from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise IntegrationError("mercado_livre", "search")

        offers: list[Offer] = []
        for item in payload["results"]:
            try:
                item_id = str(item["id"])
                title = str(item["title"]).strip()
                price = float(item["price"])
                image_url = item.get("thumbnail")
                # No official affiliate-link API is currently documented.
                # Skip results rather than publishing an untracked listing URL.
                affiliate_url = settings.meli_affiliate_url_template
                if not item_id or not title or price <= 0 or not affiliate_url:
                    continue
                if "{item_id}" not in affiliate_url:
                    continue
                offers.append(
                    Offer(
                        marketplace="mercado_livre",
                        external_id=item_id,
                        title=title[:500],
                        price=price,
                        image_url=image_url,
                        affiliate_url=affiliate_url.replace("{item_id}", quote(item_id, safe="")),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return offers
