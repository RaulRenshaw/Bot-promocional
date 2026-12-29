import hashlib
import json
import time
import requests
from app.config import settings
from app.collectors.base import Offer
from app.core.errors import IntegrationError

ENDPOINT = "https://open-api.affiliate.shopee.com.br/graphql"

class ShopeeCollector:
    def search(self, keyword: str) -> list[Offer]:
        if not settings.shopee_app_id or not settings.shopee_secret:
            return []
        query = ("{ productOfferV2(keyword: %s, sortType: 2, page: 1, limit: 20) "
                 "{ nodes { itemId productName priceMin imageUrl offerLink } } }") % json.dumps(keyword, ensure_ascii=False)
        body = json.dumps({"query": query}, ensure_ascii=False, separators=(",", ":"))
        timestamp = str(int(time.time()))
        signature = hashlib.sha256((settings.shopee_app_id + timestamp + body + settings.shopee_secret).encode()).hexdigest()
        try:
            response = requests.post(ENDPOINT, data=body.encode(), headers={
                "Content-Type": "application/json",
                "Authorization": f"SHA256 Credential={settings.shopee_app_id}, Timestamp={timestamp}, Signature={signature}",
            }, timeout=30)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            retryable = isinstance(exc, requests.RequestException) and (
                status is None or status == 429 or status >= 500
            )
            raise IntegrationError("shopee", "search", retryable=retryable) from exc
        if not isinstance(payload, dict) or payload.get("errors"):
            raise IntegrationError("shopee", "search")
        nodes = payload.get("data", {}).get("productOfferV2", {}).get("nodes", [])
        offers = []
        for item in nodes:
            try:
                price = float(item.get("priceMin") or 0)
                if price <= 0 or not item.get("offerLink") or not item.get("itemId"):
                    continue
                offers.append(Offer("shopee", str(item["itemId"]), item.get("productName", "Produto")[:500], price,
                                    item.get("imageUrl"), item["offerLink"]))
            except (TypeError, ValueError):
                continue
        return offers
