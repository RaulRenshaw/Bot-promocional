"""Amazon Associates product search through the current Creators API."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

import requests

from app.collectors.base import Offer
from app.config import settings
from app.core.errors import IntegrationError

CREATORS_API = "https://creatorsapi.amazon/catalog/v1/searchItems"
TOKEN_ENDPOINTS = {
    "3.1": "https://api.amazon.com/auth/o2/token",
    "3.2": "https://api.amazon.co.uk/auth/o2/token",
    "3.3": "https://api.amazon.co.jp/auth/o2/token",
}


class AmazonCollector:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self._access_token: str | None = None
        self._token_expires_at = datetime.min.replace(tzinfo=timezone.utc)

    def search(self, keyword: str) -> list[Offer]:
        if not all((settings.amazon_creator_credential_id,
                    settings.amazon_creator_credential_secret,
                    settings.amazon_partner_tag)):
            return []
        if not keyword.strip():
            return []

        try:
            token = self._get_access_token()
            response = self.session.post(
                CREATORS_API,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "x-marketplace": settings.amazon_marketplace,
                },
                json={
                    "partnerTag": settings.amazon_partner_tag,
                    "marketplace": settings.amazon_marketplace,
                    "keywords": keyword.strip(),
                    "searchIndex": "All",
                    "availability": "Available",
                    "itemCount": 10,
                    "resources": [
                        "images.primary.medium",
                        "itemInfo.title",
                        "offersV2.listings.price",
                    ],
                },
                timeout=30,
            )
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            retryable = isinstance(exc, requests.RequestException) and (
                status is None or status == 429 or status >= 500
            )
            raise IntegrationError("amazon", "search", retryable=retryable) from exc

        if not isinstance(payload, dict) or payload.get("errors"):
            raise IntegrationError("amazon", "search")
        search_result = payload.get("searchResult")
        if not isinstance(search_result, dict):
            raise IntegrationError("amazon", "search")
        items = search_result.get("items", [])
        if not isinstance(items, list):
            raise IntegrationError("amazon", "search")

        offers: list[Offer] = []
        for item in items:
            try:
                item_id = str(item["asin"])
                title = str(item["itemInfo"]["title"]["displayValue"]).strip()
                listings = item["offersV2"]["listings"]
                price = float(listings[0]["price"]["amount"])
                image_url = item.get("images", {}).get("primary", {}).get("medium", {}).get("url")
                affiliate_url = item["detailPageURL"]
                parsed_url = urlsplit(affiliate_url)
                link_tag = parse_qs(parsed_url.query).get("tag", [""])[0]
                if (not item_id or not title or price <= 0 or parsed_url.scheme != "https"
                        or parsed_url.hostname != settings.amazon_marketplace
                        or link_tag != settings.amazon_partner_tag):
                    continue
                offers.append(Offer("amazon", item_id, title[:500], price, image_url, affiliate_url, availability="available"))
            except (KeyError, IndexError, TypeError, ValueError):
                continue
        return offers

    def _get_access_token(self) -> str:
        now = datetime.now(timezone.utc)
        if self._access_token and now < self._token_expires_at:
            return self._access_token

        try:
            response = self.session.post(
                TOKEN_ENDPOINTS[settings.amazon_creator_version],
                headers={"Content-Type": "application/json"},
                json={
                    "grant_type": "client_credentials",
                    "client_id": settings.amazon_creator_credential_id,
                    "client_secret": settings.amazon_creator_credential_secret,
                    "scope": "creatorsapi::default",
                },
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            token = payload["access_token"]
            expires_in = max(int(payload.get("expires_in", 3600)), 60)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            retryable = isinstance(exc, requests.RequestException) and (
                status is None or status == 429 or status >= 500
            )
            raise IntegrationError("amazon", "authentication", retryable=retryable) from exc

        self._access_token = token
        self._token_expires_at = now + timedelta(seconds=expires_in - 60)
        return token
