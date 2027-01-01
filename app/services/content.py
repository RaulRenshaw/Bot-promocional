from app.config import settings
from app.collectors.base import Offer


def build_caption(offer: Offer, channel: str = "telegram", link_url: str | None = None) -> str:
    """Build factual, channel-sized copy from observed product data only."""
    price = f"{offer.price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if channel == "instagram":
        channel_url = settings.instagram_channel_url or "https://t.me/ofertasDoVoid"
        caption = (f"🔥 {offer.title[:150]}\n\n"
                   f"💰 R$ {price}\n\n"
                   f"📲 Ofertas todo dia no Telegram:\n{channel_url}\n"
                   f"🔗 Link também na bio.")
        return caption[:2200]
    target = link_url or offer.affiliate_url
    caption = (f"🔥 {offer.title[:180]}\n\n"
               f"💰 R$ {price}\n"
               f"🛒 Acesse: {target}")
    # Telegram offers go out without the affiliate disclosure line.
    if channel != "telegram":
        caption += f"\n\n{settings.disclosure_text}"
    return caption[:1024]


def append_coupon(caption: str, code: str, discount_text: str | None = None,
                  description: str | None = None, limit: int = 1024) -> str:
    """Append a coupon line without exceeding the channel caption limit."""
    code = (code or "").strip()
    if not code:
        return caption
    detail = (discount_text or "").strip()
    if not detail and description:
        detail = description.strip()[:100]
    for line in (
        f"\n\n🎟️ Cupom: {code}" + (f" — {detail}" if detail else ""),
        f"\n\n🎟️ Cupom: {code}",
    ):
        if len(caption) + len(line) <= limit:
            return caption + line
    return caption
