import requests
from app.config import settings
from app.core.errors import IntegrationError

def publish_photo(image_url: str, caption: str) -> str | None:
    if not settings.telegram_token or not settings.telegram_chat_id:
        raise IntegrationError("telegram", "configuration")
    method = "sendPhoto" if image_url else "sendMessage"
    data = {"chat_id": settings.telegram_chat_id, "caption" if image_url else "text": caption}
    if image_url:
        data["photo"] = image_url
    try:
        response = requests.post(f"https://api.telegram.org/bot{settings.telegram_token}/{method}", json=data, timeout=45)
        response.raise_for_status()
        result = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("telegram", "publish", retryable=True) from exc
    if not isinstance(result, dict) or not result.get("ok"):
        raise IntegrationError("telegram", "publish")
    message = result.get("result") or {}
    return str(message.get("message_id")) if message.get("message_id") is not None else None
