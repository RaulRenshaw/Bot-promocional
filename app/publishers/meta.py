"""Optional official Meta Cloud API publishers."""
import time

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


def _instagram_api_bases(token: str) -> tuple[str, ...]:
    """Pick the Graph host that matches the token kind, with a fallback.

    Tokens from "Instagram API with Instagram Login" start with IG and live on
    graph.instagram.com; Facebook Login user tokens start with EAA and live on
    graph.facebook.com.
    """
    if token.startswith("IG"):
        return ("https://graph.instagram.com",)
    if token.startswith("EAA"):
        return ("https://graph.facebook.com", "https://graph.instagram.com")
    return ("https://graph.instagram.com", "https://graph.facebook.com")


def _oauth_error_code(response) -> int:
    try:
        return int(response.json().get("error", {}).get("code") or 0)
    except (ValueError, TypeError, AttributeError):
        return 0


def _publish_instagram_media(image_url: str | None, caption: str | None,
                             media_type: str | None = None) -> str:
    if not (settings.instagram_access_token and settings.instagram_user_id and image_url):
        raise IntegrationError("instagram", "configuration")
    token = settings.instagram_access_token
    last_status: int | None = None
    for host in _instagram_api_bases(token):
        base = f"{host}/{settings.meta_api_version}/{settings.instagram_user_id}"
        payload = {"image_url": image_url, "access_token": token}
        if caption:
            payload["caption"] = caption
        if media_type:
            payload["media_type"] = media_type
        try:
            created = requests.post(f"{base}/media", data=payload, timeout=60)
        except requests.RequestException as exc:
            raise IntegrationError("instagram", "publish", retryable=True) from exc
        last_status = created.status_code
        if created.status_code != 200:
            # 190 = token not valid for this API host; the other host may accept it.
            if _oauth_error_code(created) == 190 or created.status_code == 404:
                continue
            raise IntegrationError("instagram", "publish",
                                   retryable=created.status_code == 429 or created.status_code >= 500)
        try:
            creation_id = created.json().get("id")
        except ValueError:
            creation_id = None
        if not creation_id:
            raise IntegrationError("instagram", "publish", retryable=False)
        # Instagram processes the image asynchronously before it can be
        # published. Poll the container status instead of publishing blind,
        # otherwise the API answers 400 "Media not ready".
        status_code = ""
        for attempt in range(20):
            try:
                status_response = requests.get(
                    f"{host}/{settings.meta_api_version}/{creation_id}",
                    params={"fields": "status_code", "access_token": token},
                    timeout=30,
                )
                status_code = str(status_response.json().get("status_code") or "")
            except (requests.RequestException, ValueError):
                status_code = ""
            if status_code == "FINISHED":
                break
            if status_code == "ERROR":
                raise IntegrationError("instagram", "publish", retryable=False)
            if attempt < 19:
                time.sleep(2)
        if status_code != "FINISHED":
            raise IntegrationError("instagram", "publish", retryable=True)
        try:
            published = requests.post(f"{base}/media_publish", data={"creation_id": creation_id,
                                       "access_token": token}, timeout=60)
        except requests.RequestException as exc:
            raise IntegrationError("instagram", "publish", retryable=True) from exc
        if published.status_code != 200:
            raise IntegrationError("instagram", "publish",
                                   retryable=published.status_code == 429 or published.status_code >= 500)
        try:
            return str(published.json().get("id", ""))
        except ValueError:
            return ""
    raise IntegrationError("instagram", "publish", retryable=last_status is None or last_status >= 500)


def publish_instagram(image_url: str | None, caption: str) -> str:
    """Publish a regular Instagram feed image post."""
    return _publish_instagram_media(image_url, caption)


def publish_instagram_story(image_url: str | None) -> str:
    """Publish an Instagram Story image (24h, no feed post)."""
    return _publish_instagram_media(image_url, None, media_type="STORIES")
