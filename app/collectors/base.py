from dataclasses import dataclass
from typing import Protocol

@dataclass
class Offer:
    marketplace: str
    external_id: str
    title: str
    price: float
    image_url: str | None
    affiliate_url: str
    availability: str | None = None
    commission_rate: float | None = None
    sales: int | None = None
    rating: float | None = None
    discount_percent: float | None = None
    shop_name: str | None = None
    shop_id: str | None = None
    product_url: str | None = None
    original_price: float | None = None
    sold_quantity: int | None = None

class Collector(Protocol):
    def search(self, keyword: str) -> list[Offer]: ...
