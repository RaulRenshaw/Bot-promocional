from app.config import settings
from app.collectors.base import Offer

def build_caption(offer: Offer) -> str:
    price = f"{offer.price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return (f"🔥 {offer.title[:180]}\n\n"
            f"💰 R$ {price}\n"
            f"🛒 Confira a oferta: {offer.affiliate_url}\n\n"
            f"{settings.disclosure_text}")
