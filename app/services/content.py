from app.config import settings
from app.collectors.base import Offer

def build_caption(offer: Offer, channel: str = "telegram") -> str:
    """Build factual, channel-sized copy from observed product data only."""
    price = f"{offer.price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    title_limit = 150 if channel == "instagram" else 180
    caption = (f"🔥 {offer.title[:title_limit]}\n\n"
               f"💰 R$ {price}\n"
               f"🛒 Acesse: {offer.affiliate_url}\n\n"
               f"{settings.disclosure_text}")
    return caption[:2200] if channel == "instagram" else caption[:1024]
