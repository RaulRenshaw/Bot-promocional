import requests
from app.config import settings

def publish_photo(image_url: str, caption: str) -> None:
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise RuntimeError("Configure TELEGRAM_TOKEN e TELEGRAM_CHAT_ID no .env")
    method = "sendPhoto" if image_url else "sendMessage"
    data = {"chat_id": settings.telegram_chat_id, "caption" if image_url else "text": caption}
    if image_url:
        data["photo"] = image_url
    response = requests.post(f"https://api.telegram.org/bot{settings.telegram_token}/{method}", json=data, timeout=45)
    response.raise_for_status()
    result = response.json()
    if not result.get("ok"):
        raise RuntimeError(result.get("description", "Telegram publication failed"))
