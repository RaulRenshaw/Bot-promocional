from app.collectors.base import Offer
from app.config import settings
from app.services.content import build_caption


def _offer():
    return Offer("shopee", "1", "Fone Teste", 49.9, "https://img.example/a.jpg",
                 "https://afiliado.example/x", "available")


def test_telegram_caption_has_affiliate_link_without_disclosure():
    caption = build_caption(_offer(), "telegram")
    assert "https://afiliado.example/x" in caption
    assert settings.disclosure_text not in caption
    assert "posso ganhar comissão" not in caption


def test_instagram_caption_points_to_telegram_channel():
    caption = build_caption(_offer(), "instagram")
    assert settings.instagram_channel_url in caption
    assert "Link também na bio" in caption
    assert "https://afiliado.example/x" not in caption
