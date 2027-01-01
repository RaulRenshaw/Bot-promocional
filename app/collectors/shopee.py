import hashlib
import json
import time

import requests

from app.collectors.base import Offer
from app.config import settings
from app.core.errors import IntegrationError

ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"
MAX_ATTEMPTS = 3
# 10000 = "System Error" (a Shopee devolve isso de forma intermitente);
# 10030 = requisições demais. Os demais códigos (ex.: 10020 credencial) não melhoram repetindo.
TRANSIENT_CODES = {10000, 10030}

PRODUCT_QUERY = """
query ProductOffers($keyword: String) {
  productOfferV2(keyword: $keyword, sortType: 2, page: 1, limit: 20) {
    nodes {
      itemId productName priceMin priceMax imageUrl offerLink productLink
      commissionRate sales ratingStar priceDiscountRate shopId shopName productCatIds
    }
  }
}
"""

SHORT_LINK_MUTATION = """
mutation GenerateShortLink($input: ShortLinkInput!) {
  generateShortLink(input: $input) { shortLink }
}
"""


def _error_code(payload: dict) -> int:
    try:
        return int(payload["errors"][0]["extensions"]["code"])
    except (KeyError, IndexError, TypeError, ValueError):
        return 0


def _graphql(query: str, variables: dict | None = None) -> dict:
    if not settings.shopee_app_id or not settings.shopee_secret:
        raise IntegrationError("shopee", "configuration")
    payload: dict = {"query": query}
    if variables is not None:
        payload["variables"] = variables
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    for attempt in range(1, MAX_ATTEMPTS + 1):
        last_attempt = attempt == MAX_ATTEMPTS
        timestamp = str(int(time.time()))
        signature = hashlib.sha256(
            (settings.shopee_app_id + timestamp + body + settings.shopee_secret).encode()
        ).hexdigest()
        try:
            response = requests.post(
                ENDPOINT,
                data=body.encode(),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"SHA256 Credential={settings.shopee_app_id}, Timestamp={timestamp}, Signature={signature}",
                },
                timeout=30,
            )
            if response.status_code == 429 or response.status_code >= 500:
                if not last_attempt:
                    time.sleep(2 * attempt)
                    continue
                raise IntegrationError("shopee", "search", retryable=True)
            response.raise_for_status()
            data = response.json()
        except IntegrationError:
            raise
        except (requests.RequestException, ValueError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            retryable = isinstance(exc, requests.RequestException) and (
                status is None or status == 429 or status >= 500
            )
            if retryable and not last_attempt:
                time.sleep(2 * attempt)
                continue
            raise IntegrationError("shopee", "search", retryable=retryable) from exc
        if not isinstance(data, dict):
            if not last_attempt:
                time.sleep(2 * attempt)
                continue
            raise IntegrationError("shopee", "search", retryable=last_attempt)
        if data.get("errors"):
            code = _error_code(data)
            if code in TRANSIENT_CODES and not last_attempt:
                time.sleep(2 * attempt)
                continue
            raise IntegrationError("shopee", "search", retryable=code in TRANSIENT_CODES)
        return data
    raise IntegrationError("shopee", "search", retryable=True)


def _float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def generate_short_link(origin_url: str, sub_ids: list[str] | None = None) -> str | None:
    """Create an official Shopee affiliate short link with optional tracking subIds."""
    if not origin_url:
        return None
    clean_sub_ids = [str(s).strip()[:50] for s in (sub_ids or []) if str(s).strip()][:5]
    variables: dict = {"input": {"originUrl": origin_url}}
    if clean_sub_ids:
        variables["input"]["subIds"] = clean_sub_ids
    data = _graphql(SHORT_LINK_MUTATION, variables)
    link = (((data.get("data") or {}).get("generateShortLink") or {}).get("shortLink") or "").strip()
    if not link.startswith("https://"):
        return None
    return link


class ShopeeCollector:
    def search(self, keyword: str) -> list[Offer]:
        if not settings.shopee_app_id or not settings.shopee_secret:
            return []
        data = _graphql(PRODUCT_QUERY, {"keyword": keyword})
        nodes = (data.get("data") or {}).get("productOfferV2", {}).get("nodes", [])
        offers = []
        for item in nodes:
            try:
                price = float(item.get("priceMin") or 0)
                if price <= 0 or not item.get("offerLink") or not item.get("itemId"):
                    continue
                commission = _float(item.get("commissionRate"))
                offers.append(Offer(
                    "shopee", str(item["itemId"]), item.get("productName", "Produto")[:500], price,
                    item.get("imageUrl"), item["offerLink"],
                    commission_rate=round(commission * 100, 2) if commission is not None and commission <= 1 else commission,
                    sales=_int(item.get("sales")),
                    rating=_float(item.get("ratingStar")),
                    discount_percent=_float(item.get("priceDiscountRate")),
                    shop_name=(str(item.get("shopName"))[:160] if item.get("shopName") else None),
                    shop_id=(str(item.get("shopId")) if item.get("shopId") else None),
                    product_url=item.get("productLink"),
                ))
            except (TypeError, ValueError):
                continue
        return offers
