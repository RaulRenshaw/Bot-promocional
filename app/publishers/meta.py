"""Optional official Meta Cloud API publishers."""
import requests

from app.config import settings
from app.core.errors import IntegrationError


def publish_whatsapp(caption: str) -> str:
    # Marketing messages outside the customer-service window must use an
    # approved template and an explicitly opted-in recipient.
    if not (settings.whatsapp_access_token and settings.whatsapp_phone_number_id
            and settings.whatsapp_recipient and settings.whatsapp_template_name
            and settings.whatsapp_recipient_opted_in):
        raise IntegrationError("whatsapp", "configuration_or_consent")
    url = (f"https://graph.facebook.com/{settings.meta_api_version}/"
           f"{settings.whatsapp_phone_number_id}/messages")
    payload = {
        "messaging_product": "whatsapp", "to": settings.whatsapp_recipient,
        "type": "template", "template": {
            "name": settings.whatsapp_template_name,
            "language": {"code": settings.whatsapp_template_language},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": caption[:900]}]}],
        },
    }
    try:
        response = requests.post(url, json=payload, headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"}, timeout=30)
        response.raise_for_status()
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("whatsapp", "publish", retryable=True) from exc
    messages = data.get("messages") if isinstance(data, dict) else None
    if not messages:
        raise IntegrationError("whatsapp", "publish")
    return str(messages[0].get("id", ""))


def publish_instagram(image_url: str | None, caption: str) -> str:
    if not (settings.instagram_access_token and settings.instagram_user_id and image_url):
        raise IntegrationError("instagram", "configuration")
    base = f"https://graph.instagram.com/{settings.meta_api_version}/{settings.instagram_user_id}"
    try:
        created = requests.post(f"{base}/media", data={"image_url": image_url, "caption": caption,
                                 "access_token": settings.instagram_access_token}, timeout=30)
        created.raise_for_status()
        creation_id = created.json().get("id")
        if not creation_id:
            raise ValueError("Missing media container ID")
        published = requests.post(f"{base}/media_publish", data={"creation_id": creation_id,
                                   "access_token": settings.instagram_access_token}, timeout=30)
        published.raise_for_status()
        return str(published.json().get("id", ""))
    except (requests.RequestException, ValueError) as exc:
        raise IntegrationError("instagram", "publish", retryable=True) from exc
